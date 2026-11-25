"""Processos locais da Calculadora Fiscal para Windows."""

from __future__ import annotations

import http.client
import os
from pathlib import Path
import queue
import secrets
import subprocess
import threading
from urllib.parse import urlencode

import simplejson


JARS = {"regular": "api-regime-geral.jar", "simples": "api-simples-nacional.jar"}
VERSION_PATHS = {"regular": "/calculadora/dados-abertos/versao", "simples": "/versao"}
CALCULATION_PATHS = {"regular": "/calculadora/observabilidade/regime-geral",
                     "simples": "/calculadora/observabilidade/simples-nacional"}
XML_LIMIT = 5 * 1024 * 1024
JSON_LIMIT = 16 * 1024 * 1024
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class EngineError(Exception):
    """Mensagem de falha adequada para exibir sem dados fiscais em logs."""


class DesktopEngines:
    def __init__(self, runtime: Path):
        self.runtime = runtime.resolve()
        self.session_key = secrets.token_urlsafe(32)
        self.closed = threading.Event()
        self.process_lock = threading.Lock()
        self.start_locks = {key: threading.Lock() for key in JARS}
        self.engines: dict[str, tuple[subprocess.Popen, int]] = {}
        self.processes: set[subprocess.Popen] = set()

    def _spawn(self, arguments: list[str], **options) -> subprocess.Popen:
        with self.process_lock:
            if self.closed.is_set():
                raise EngineError("A calculadora está encerrando.")
            try:
                process = subprocess.Popen(arguments, cwd=self.runtime, creationflags=NO_WINDOW,
                                           stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                           stderr=subprocess.DEVNULL, **options)
            except OSError as exc:
                raise EngineError("Não foi possível iniciar o componente instalado.") from exc
            self.processes.add(process)
            return process

    def _forget(self, process: subprocess.Popen) -> None:
        with self.process_lock:
            self.processes.discard(process)

    @staticmethod
    def _stop(process: subprocess.Popen) -> None:
        try:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            try:
                process.kill()
                process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                pass

    def _start_engine(self, kind: str) -> tuple[subprocess.Popen, int]:
        java = self.runtime / "java" / "bin" / "java.exe"
        jar = self.runtime / JARS[kind]
        db = self.runtime / "calculadora" / "db" / "calculadora-pro.db"
        for file in (java, jar, db):
            if not file.is_file():
                raise EngineError(f"Instalação incompleta. Falta {file.name}.")

        ignored = {"JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "_JAVA_OPTIONS", "CLASSPATH",
                   "DB_DOWNLOAD_URL", "LOGGING_CONFIG", "VERSAO_URL", "VERSAO_OFFLINE_URL"}
        env = {key: value for key, value in os.environ.items()
               if key.upper() not in ignored
               and not key.upper().startswith(("SPRING_", "FISCAL_", "SERVER_", "MANAGEMENT_"))}
        env["FISCAL_DESKTOP_TOKEN"] = self.session_key
        arguments = [str(java), "-Xmx512m", "-jar", str(jar), "--spring.profiles.active=offline",
                     "--spring.config.location=classpath:/", "--fiscal.desktop.enabled=true",
                     "--server.address=127.0.0.1", "--server.port=0",
                     "--server.forward-headers-strategy=NONE", "--management.server.port=-1",
                     "--springdoc.api-docs.enabled=false", "--springdoc.swagger-ui.enabled=false",
                     "--spring.main.banner-mode=OFF", "--logging.level.root=OFF"]
        process = self._spawn(arguments, env=env)
        ready = queue.Queue()

        def read_port() -> None:
            with process.stdout as output:
                for line in output:
                    if line.startswith(b"FISCAL_DESKTOP_READY "):
                        port = line.split()[-1]
                        if port.isdigit() and 0 < int(port) < 65536:
                            ready.put(int(port))
                ready.put(None)

        threading.Thread(target=read_port, daemon=True).start()
        try:
            port = ready.get(timeout=45)
            if port is None or self.closed.is_set() or process.poll() is not None:
                raise EngineError("O motor fiscal encerrou durante a inicialização.")
            return process, port
        except (queue.Empty, EngineError) as exc:
            self._stop(process)
            process.stdin.close()
            self._forget(process)
            if isinstance(exc, queue.Empty):
                raise EngineError("O motor fiscal demorou para iniciar.") from exc
            raise

    def _endpoint(self, kind: str) -> int:
        with self.start_locks[kind]:
            running = self.engines.get(kind)
            if running and running[0].poll() is None and not self.closed.is_set():
                return running[1]
            if running:
                running[0].stdin.close()
                self._forget(running[0])
            running = self._start_engine(kind)
            self.engines[kind] = running
            return running[1]

    def _request(self, kind: str, route: str, payload: dict | None = None):
        port = self._endpoint(kind)
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        headers = {"X-Fiscal-Session": self.session_key, "Accept": "application/json"}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = simplejson.dumps(payload, ensure_ascii=False, use_decimal=True).encode("utf-8")
        try:
            connection.request("POST" if payload is not None else "GET", "/api" + route, body, headers)
            response = connection.getresponse()
            if response.status != 200:
                if response.status in (400, 422):
                    raise EngineError(f"O motor recusou os dados da consulta ({response.status}). Confira a competência e os campos.")
                if response.status == 404:
                    raise EngineError("Consulta sem resultado para os dados e a data informados (404).")
                raise EngineError(f"O motor não concluiu a consulta (HTTP {response.status}).")
            data = response.read(JSON_LIMIT + 1)
            if len(data) > JSON_LIMIT:
                raise EngineError("A resposta excedeu o limite da consulta.")
            versions = {"motor": response.getheader("X-CALC-APP-VERSION"),
                        "base": response.getheader("X-CALC-DB-VERSION")}
            return simplejson.loads(data, use_decimal=True), versions
        except (OSError, http.client.HTTPException, ValueError) as exc:
            raise EngineError("O motor local não respondeu com dados válidos. Abra o diagnóstico.") from exc
        finally:
            connection.close()

    def calculate(self, kind: str, payload: dict):
        return self._request(kind, CALCULATION_PATHS[kind], payload)

    def version(self, kind: str):
        return self._request(kind, VERSION_PATHS[kind])[0]

    def classification(self, kind: str, code: str, day: str, document: str = ""):
        query = urlencode({"data": day})
        if kind == "regular":
            route = f"/calculadora/dados-abertos/classificacoes-tributarias/cbs-ibs/class-trib/{code}"
        else:
            route = "/calculadora/simples-nacional/atividades"
            query = urlencode({"data": day, "cClassTrib": code, "tpDoc": document})
        return self._request(kind, f"{route}?{query}")[0]

    def generate_pdf(self, path: Path) -> bytes:
        executable = self.runtime / "danfse.exe"
        if not executable.is_file():
            raise EngineError("O gerador DANFSe está ausente da instalação.")
        if not path.is_file() or path.suffix.lower() != ".xml":
            raise EngineError("Escolha um arquivo XML da NFS-e nacional.")
        try:
            with path.open("rb") as stream:
                xml = stream.read(XML_LIMIT + 1)
        except OSError as exc:
            raise EngineError("Não foi possível ler o XML selecionado.") from exc
        if not xml.strip() or len(xml) > XML_LIMIT:
            raise EngineError("Selecione um XML preenchido de até 5 MiB.")
        process = self._spawn([str(executable)])
        try:
            pdf, _ = process.communicate(xml, timeout=30)
            if process.returncode == 2:
                raise EngineError("O gerador recusou o XML. Confira se o arquivo é uma NFS-e nacional.")
            if process.returncode != 0 or not pdf.startswith(b"%PDF-"):
                raise EngineError("O gerador não retornou um PDF válido.")
            return pdf
        except subprocess.TimeoutExpired as exc:
            raise EngineError("Tempo limite atingido durante a geração do DANFSe.") from exc
        finally:
            self._stop(process)
            self._forget(process)

    def close(self) -> None:
        self.closed.set()
        with self.process_lock:
            processes = tuple(self.processes)
        for process in processes:
            self._stop(process)
