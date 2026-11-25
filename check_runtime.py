"""Teste funcional dos componentes locais a partir de uma pasta runtime."""

import http.client
import re
import sys
import uuid
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from desktop_engines import DesktopEngines, EngineError
from app import format_totals


def verify_danfse(engines):
    source = Path(__file__).resolve().parent / "calculadora-rtc-gerador-danfse" / "internal" / "service"
    sample = (source / "danfse_preparation_test.go").read_text(encoding="utf-8")
    xml = re.search(r"<NFSe versao=.*?</NFSe>", sample, re.DOTALL).group()
    with TemporaryDirectory() as directory:
        note = Path(directory) / "nota-teste.xml"
        note.write_text(xml, encoding="utf-8")
        assert engines.generate_pdf(note).startswith(b"%PDF-")
        note.write_text("<arquivo/>", encoding="utf-8")
        try:
            engines.generate_pdf(note)
        except EngineError as exc:
            assert "recusou" in str(exc)
        else:
            raise AssertionError("O gerador aceitou um XML que não contém uma NFS-e.")
    print("DANFSe validado por entrada e saída de processo.")


def get_status(port, route, headers):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", "/api" + route, headers=headers)
        return connection.getresponse().status
    finally:
        connection.close()


def verify(runtime):
    engines = DesktopEngines(runtime)
    try:
        for kind in ("regular", "simples"):
            version = engines.version(kind)
            assert version.get("versaoDb"), f"Base fiscal ausente no motor {kind}."
            _, port = engines.engines[kind]
            route = "/versao" if kind == "simples" else "/calculadora/dados-abertos/versao"
            session = {"X-Fiscal-Session": engines.session_key}
            assert get_status(port, route, {}) == 403
            assert get_status(port, route, session | {"Origin": "https://example.invalid"}) == 403
            assert get_status(port, "/versao/status", session) == 404
            assert get_status(port, route, session) == 200
            print(f"{kind}: base {version['versaoDb']} e autenticação local verificadas.")
        sample = {"id": uuid.uuid4().hex, "versao": "1.0.0", "dhFatoGerador": "2027-03-10T10:00:00-03:00",
                  "municipio": 4314902, "uf": "RS", "itens": [
                      {"numero": 1, "ncm": "10063021", "cst": "200", "cClassTrib": "200003",
                       "baseCalculo": Decimal("100.00"), "quantidade": Decimal("20"), "unidade": "KG",
                       "aliquotasNominais": {"cbs": Decimal("8.8"), "ibsEstadual": Decimal("0.05"),
                                            "ibsMunicipal": Decimal("0.05")}}]}
        response, versions = engines.calculate("regular", sample)
        assert response["objetos"][0]["estadoItem"] == "CALCULO_SIMULADO"
        assert versions["base"]
        sample = {"id": uuid.uuid4().hex, "versao": "2.0.0", "data": "2027-03-15", "tpDoc": "55", "CRT": "1",
                  "itens": [{"numero": 1, "cAtivSN": "01", "cClassTrib": "000001", "baseCalculo": "950.00",
                             "valorImpostoSeletivo": "50.00", "pIBSSN": "1.25", "pCBSSN": "2.75"}]}
        response, versions = engines.calculate("simples", sample)
        assert response["objetos"][0]["estadoItem"] == "CALCULADO"
        assert versions["base"]
        assert response["objetos"][0]["tribCalc"]["vIBSSN"] == "11.88"
        assert response["objetos"][0]["tribCalc"]["vCBSSN"] == "26.12"
        formatted = format_totals(response, "simples")
        assert "IBS: R$ 11,88" in formatted and "CBS: R$ 26,12" in formatted
        print("Casos fiscais de referência executados.")
    finally:
        processes = [process for process, _ in engines.engines.values()]
        engines.close()
        assert all(process.poll() is not None for process in processes), "Um motor permaneceu ativo."


if __name__ == "__main__":
    runtime = Path(sys.argv[1])
    with_generator = DesktopEngines(runtime)
    try:
        verify_danfse(with_generator)
    finally:
        with_generator.close()
    verify(runtime)
