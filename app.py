from __future__ import annotations

import re
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import simplejson

from desktop_engines import DesktopEngines, EngineError


ROOT = Path(__file__).resolve().parent
APP_VERSION = "0.3.0"
FONT = "Cascadia Code"
COLORS = {
    "bg": "#f8f7fa",
    "surface": "#ffffff",
    "border": "#dfdbe5",
    "text": "#292539",
    "muted": "#60596c",
    "accent": "#554478",
    "accent_soft": "#efe9f9",
    "hover": "#e6dbf5",
    "accent_dark": "#463663",
    "success": "#2e6152",
    "success_soft": "#edf6f2",
    "warning": "#825315",
}
REGULAR_EXAMPLE = {
    "data": "2027-03-10", "uf": "RS", "municipio": "4314902", "ncm": "10063021",
    "cclass": "200003", "base": "100,00", "quantidade": "20", "unidade": "KG",
    "cbs": "8,8", "ibs_uf": "0,05", "ibs_mun": "0,05",
}
SIMPLE_EXAMPLE = {
    "data": "2027-03-15", "tpdoc": "55", "crt": "1", "atividade": "01",
    "cclass": "000001", "base": "950,00", "ibs": "1,25", "cbs": "2,75", "is": "50,00",
}


def parse_number(value: str, label: str, *, optional: bool = False) -> Decimal:
    """Aceita os formatos mais comuns do contador: 1234,56 e 1.234,56."""
    raw = value.strip().replace("R$", "").replace(" ", "")
    if not raw and optional:
        return Decimal(0)
    if re.fullmatch(r"\d{1,12}(?:[.,]\d{1,6})?", raw):
        return Decimal(raw.replace(",", "."))
    if re.fullmatch(r"\d{1,3}(?:\.\d{3}){1,3},\d{1,6}", raw):
        return Decimal(raw.replace(".", "").replace(",", "."))
    raise ValueError(f"Preencha {label} com um número válido, como 1.234,56.")


def parse_date(value: str) -> date:
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            pass
    raise ValueError("Informe uma data válida no formato AAAA-MM-DD.")


def require_digits(value: str, length: int, label: str) -> str:
    if not re.fullmatch(rf"[0-9]{{{length}}}", value.strip()):
        raise ValueError(f"Informe {label} com {length} dígitos.")
    return value.strip()


def money(value: Decimal) -> str:
    return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def compact_json(value: object) -> str:
    return simplejson.dumps(value, ensure_ascii=False, indent=2, use_decimal=True)


def runtime_directory(project: Path) -> Path:
    runtime = project / "runtime"
    if getattr(sys, "frozen", False) or runtime.is_dir():
        return runtime
    packaged = sorted(
        project.glob("dist/CalculadoraFiscal-*/CalculadoraFiscal/_internal/runtime"), reverse=True
    )
    return next((path for path in packaged if path.is_dir()), runtime)


class ResultText(tk.Text):
    """Mostra trechos completos, sem reescrever os valores já exibidos."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, height=11, width=26, background=COLORS["surface"],
                         foreground=COLORS["text"], relief="flat", font=(FONT, 9),
                         padx=18, pady=10, wrap="word", cursor="arrow", state="disabled")
        self.pending_reveal: str | None = None
        self.tag_configure("heading", font=(FONT, 9, "bold"), spacing1=10, spacing3=4,
                           foreground=COLORS["text"])
        self.tag_configure("headline", font=(FONT, 18, "bold"),
                           foreground=COLORS["accent"], spacing3=8)
        self.tag_configure("value", font=(FONT, 10, "bold"), foreground=COLORS["text"],
                           spacing3=5)
        self.tag_configure("muted", foreground=COLORS["muted"], spacing3=5)
        self.tag_configure("success", foreground=COLORS["success"], font=(FONT, 9, "bold"),
                           spacing3=7)
        self.tag_configure("warning", foreground=COLORS["warning"], font=(FONT, 9, "bold"),
                           spacing3=7)
        self.tag_configure("item", font=(FONT, 9, "bold"), spacing1=4, spacing3=3)

    def show_message(self, message: str, tag: str = "muted") -> None:
        self.clear()
        self._append(((message, tag),))

    def clear(self) -> None:
        if self.pending_reveal is not None:
            self.after_cancel(self.pending_reveal)
            self.pending_reveal = None
        self.configure(state="normal")
        self.delete("1.0", "end")
        self.configure(state="disabled")
        self.yview_moveto(0.0)

    def _append(self, group: tuple[tuple[str, str], ...]) -> None:
        self.configure(state="normal")
        for text, tag in group:
            self.insert("end", text, (tag,) if tag else ())
        self.configure(state="disabled")

    def reveal(self, groups: list[tuple[tuple[str, str], ...]], done) -> None:
        self.clear()
        steps = iter(groups)

        def advance() -> None:
            self.pending_reveal = None
            group = next(steps, None)
            if group is None:
                done()
                return
            self._append(group)
            self.pending_reveal = self.after(135, advance)

        advance()


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Calculadora Fiscal | Reforma Tributária")
        self.geometry("1000x640")
        self.minsize(900, 590)
        self.configure(bg=COLORS["bg"])
        self.services = DesktopEngines(runtime_directory(ROOT))
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.busy = False
        self.tab_animation: str | None = None
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._configure_styles()
        self._build_shell()
        self.notebook.bind("<<NotebookTabChanged>>", self._animate_tab)

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TNotebook", background=COLORS["bg"], borderwidth=0)
        style.configure("TNotebook.Tab", background=COLORS["surface"], foreground=COLORS["muted"],
                        bordercolor=COLORS["border"], padding=(18, 9), font=(FONT, 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", COLORS["accent_soft"]), ("active", COLORS["bg"])],
                  foreground=[("selected", COLORS["accent"])],
                  bordercolor=[("selected", COLORS["accent"]), ("focus", COLORS["accent"])])
        style.configure("TFrame", background=COLORS["surface"])
        style.configure("Workspace.TFrame", background=COLORS["bg"])
        style.configure("TLabel", background=COLORS["surface"], foreground=COLORS["text"], font=(FONT, 9))
        style.configure("Muted.TLabel", background=COLORS["surface"], foreground=COLORS["muted"], font=(FONT, 9))
        style.configure("Heading.TLabel", background=COLORS["surface"], foreground=COLORS["text"],
                        font=(FONT, 11, "bold"))
        style.configure("Title.TLabel", background=COLORS["surface"], foreground=COLORS["text"], font=(FONT, 18, "bold"))
        style.configure("Subtitle.TLabel", background=COLORS["surface"], foreground=COLORS["muted"], font=(FONT, 9))
        style.configure("Page.TLabel", background=COLORS["bg"], foreground=COLORS["muted"], font=(FONT, 9))
        style.configure("TButton", background=COLORS["surface"], foreground=COLORS["text"],
                        bordercolor=COLORS["border"], padding=(12, 7), font=(FONT, 9))
        style.map("TButton", background=[("active", COLORS["accent_soft"])],
                  bordercolor=[("focus", COLORS["accent"])])
        style.configure("Primary.TButton", background=COLORS["accent"], foreground=COLORS["surface"],
                        bordercolor=COLORS["accent"], padding=(14, 7), font=(FONT, 9, "bold"))
        style.map("Primary.TButton", background=[("disabled", COLORS["accent_soft"]), ("active", COLORS["accent_dark"])],
                  foreground=[("disabled", COLORS["muted"])])
        style.configure("Pastel.TMenubutton", background=COLORS["accent_soft"], foreground=COLORS["accent"],
                        bordercolor=COLORS["border"], padding=(10, 7), font=(FONT, 9, "bold"))
        style.map("Pastel.TMenubutton", background=[("active", COLORS["hover"])],
                  bordercolor=[("focus", COLORS["accent"])])
        style.configure("Treeview", background=COLORS["surface"], fieldbackground=COLORS["surface"],
                        foreground=COLORS["text"], rowheight=25, bordercolor=COLORS["border"], font=(FONT, 9))
        style.configure("Treeview.Heading", background=COLORS["accent_soft"], foreground=COLORS["accent"],
                        font=(FONT, 8, "bold"), padding=(6, 5))
        style.map("Treeview", background=[("selected", COLORS["hover"])],
                  foreground=[("selected", COLORS["text"])])
        style.configure("TEntry", fieldbackground=COLORS["surface"], foreground=COLORS["text"],
                        bordercolor=COLORS["border"], lightcolor=COLORS["border"], darkcolor=COLORS["border"],
                        padding=(7, 5), font=(FONT, 9))
        style.map("TEntry", bordercolor=[("focus", COLORS["accent"])],
                  fieldbackground=[("disabled", COLORS["bg"])])
        style.configure("TCombobox", fieldbackground=COLORS["surface"], foreground=COLORS["text"],
                        bordercolor=COLORS["border"], padding=(7, 5), font=(FONT, 9))
        style.map("TCombobox", fieldbackground=[("readonly", COLORS["surface"])],
                  bordercolor=[("focus", COLORS["accent"])])
        style.configure("Horizontal.TProgressbar", background=COLORS["accent"], troughcolor=COLORS["accent_soft"],
                        bordercolor=COLORS["accent_soft"], thickness=4)

    def _build_shell(self) -> None:
        header = ttk.Frame(self, padding=(22, 12))
        header.pack(fill="x")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="Calculadora Fiscal", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(header, text="Reforma Tributária do Consumo",
                  style="Subtitle.TLabel").grid(row=1, column=0, sticky="w", pady=(3, 0))
        self.tools_menu = self._menu(header, "Ferramentas", 1, self._refresh_tools)
        self.tools_menu.add_command(label="Consultar classificação por data",
                                    command=lambda: self.active_tab().lookup())
        self.tools_menu.add_command(label="Exportar memória de cálculo",
                                    command=lambda: self.active_tab().export_memory())
        help_menu = self._menu(header, "Ajuda", 2)
        help_menu.add_command(label="Diagnóstico dos motores", command=self.diagnostics)
        help_menu.add_command(label="Como usar esta aba", command=lambda: self.active_tab().show_help())

        progress_track = tk.Frame(self, background=COLORS["accent_soft"], height=4)
        progress_track.pack(fill="x")
        progress_track.pack_propagate(False)
        self.progress = ttk.Progressbar(progress_track, mode="indeterminate")
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=18, pady=(12, 12))
        self.notebook.add(RegularTab(self.notebook, self), text="Regime Regular")
        self.notebook.add(SimpleTab(self.notebook, self), text="Simples Nacional")
        self.notebook.add(DanfseTab(self.notebook, self), text="Gerar DANFSe")
        self.notebook.enable_traversal()

    def _menu(self, parent, label: str, column: int, postcommand=None) -> tk.Menu:
        button = ttk.Menubutton(parent, text=label, style="Pastel.TMenubutton", direction="below", takefocus=True)
        button.grid(row=0, column=column, rowspan=2, padx=(8, 0))
        menu = tk.Menu(button, tearoff=False, font=(FONT, 9), postcommand=postcommand,
                       background=COLORS["surface"], foreground=COLORS["text"],
                       activebackground=COLORS["accent_soft"], activeforeground=COLORS["accent"])
        button.configure(menu=menu)
        return menu

    def active_tab(self) -> BaseTab:
        return self.nametowidget(self.notebook.select())

    def _refresh_tools(self) -> None:
        tab = self.active_tab()
        has_calculation = isinstance(tab, (RegularTab, SimpleTab))
        self.tools_menu.entryconfigure(0, state="normal" if has_calculation and not self.busy else "disabled")
        self.tools_menu.entryconfigure(1, state="normal" if tab.memory is not None else "disabled")

    def show_text(self, title: str, value: str) -> None:
        window = tk.Toplevel(self)
        window.title(title)
        window.geometry("660x440")
        window.transient(self)
        body = ttk.Frame(window, padding=14)
        body.pack(fill="both", expand=True)
        text = tk.Text(body, wrap="word", font=(FONT, 9), padx=9, pady=9)
        scroll = ttk.Scrollbar(body, command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        text.insert("1.0", value)
        text.configure(state="disabled")

    def diagnostics(self) -> None:
        def check():
            lines = [f"Calculadora Fiscal {APP_VERSION}"]
            for key, label in (("regular", "Regime Regular"), ("simples", "Simples Nacional")):
                try:
                    version = self.services.version(key)
                    visible = {name: version.get(name) for name in
                               ("versaoApp", "versaoDb", "versaoAplicacao", "versaoBaseDados") if version.get(name)}
                    formatted = "\n".join(f"  {name}: {value}" for name, value in visible.items())
                    lines.append(f"{label} disponível\n{formatted}")
                except EngineError as exc:
                    lines.append(f"{label} — {exc}")
            present = (self.services.runtime / "danfse.exe").is_file()
            lines.append("DANFSe — arquivo do gerador encontrado" if present else "DANFSe — gerador ausente")
            if not (self.services.runtime / "java" / "bin" / "java.exe").is_file():
                lines.append("Extraia o pacote completo. Ao rodar pelo Python, copie a pasta runtime "
                             "do pacote para junto de app.py.")
            return "\n\n".join(lines)
        self.run_task(check, lambda value: self.show_text("Diagnóstico dos motores", value))

    def run_task(self, operation, done, failed=None) -> bool:
        if self.busy:
            messagebox.showinfo("Operação em andamento", "Aguarde a consulta atual.", parent=self)
            return False
        self.busy = True
        self.progress.pack(fill="both", expand=True)
        self.progress.start(16)
        future = self.worker.submit(operation)

        def poll():
            if not future.done():
                self.after(60, poll)
                return
            self.busy = False
            self.progress.stop()
            self.progress.pack_forget()
            try:
                value = future.result()
            except EngineError as exc:
                if failed:
                    failed(str(exc))
                else:
                    messagebox.showwarning("Consulta indisponível", str(exc), parent=self)
            except Exception:
                text = "A operação encontrou uma falha inesperada. Verifique a instalação no diagnóstico."
                if failed:
                    failed(text)
                else:
                    messagebox.showwarning("Falha na operação", text, parent=self)
            else:
                done(value)
        self.after(60, poll)
        return True

    def close(self) -> None:
        self.services.close()
        self.worker.shutdown(wait=False, cancel_futures=True)
        self.destroy()

    def _animate_tab(self, _event: tk.Event[tk.Misc] | None = None) -> None:
        """Dá feedback visual leve quando o contador troca de cálculo."""
        tab = self.active_tab()
        if self.tab_animation is not None:
            self.after_cancel(self.tab_animation)
        for tab_id in self.notebook.tabs():
            self.nametowidget(tab_id).configure(padding=BaseTab.padding)
        self._ease_tab(tab, 0)

    def _ease_tab(self, tab: ttk.Frame, step: int) -> None:
        left, top, right, bottom = BaseTab.padding
        if step >= 6:
            tab.configure(padding=BaseTab.padding)
            self.tab_animation = None
            return
        tab.configure(padding=(left + 6 - step, top, right, bottom))
        self.tab_animation = self.after(18, lambda: self._ease_tab(tab, step + 1))


class BaseTab(ttk.Frame):
    padding = (12, 12, 12, 3)
    field_row_gap = 6
    help_text = ""

    def __init__(self, parent: tk.Misc, app: App, title: str, description: str) -> None:
        super().__init__(parent, padding=self.padding, style="Workspace.TFrame")
        self.app = app
        self.title_text = title
        self.memory = None
        self.pending_calculation: dict | None = None
        ttk.Label(self, text=description, style="Page.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))

    def show_help(self) -> None:
        self.app.show_text(self.title_text, self.help_text)

    def card(self, parent: tk.Misc, **kwargs: object) -> tk.Frame:
        frame = tk.Frame(parent, bg=COLORS["surface"], highlightbackground=COLORS["border"],
                         highlightthickness=1, bd=0, **kwargs)
        return frame

    def calculation_cards(self, example_command) -> tuple[tk.Frame, tk.Frame]:
        self.columnconfigure(0, weight=4)
        self.columnconfigure(1, weight=2)
        self.rowconfigure(1, weight=1)
        fields = self.card(self)
        fields.grid(row=1, column=0, sticky="nsew", padx=(0, 12))
        result = self.card(self)
        result.grid(row=1, column=1, sticky="nsew")
        header = ttk.Frame(fields, padding=(14, 8, 14, 3))
        header.pack(fill="x")
        ttk.Label(header, text="Dados da operação", style="Heading.TLabel").pack(side="left")
        ttk.Button(header, text="Carregar exemplo", command=example_command).pack(side="right")
        return fields, result

    def field(self, parent: tk.Misc, label: str, variable: tk.StringVar, row: int, column: int,
              width: int = 18, values: tuple[str, ...] | None = None) -> ttk.Entry | ttk.Combobox:
        ttk.Label(parent, text=label).grid(row=row * 2, column=column, sticky="w", padx=(0, 8), pady=(0, 4))
        if values:
            control = ttk.Combobox(parent, textvariable=variable, values=values, width=width, state="readonly", font=(FONT, 9))
        else:
            control = ttk.Entry(parent, textvariable=variable, width=width, font=(FONT, 9))
        control.grid(row=row * 2 + 1, column=column, sticky="ew", padx=(0, 8), pady=(0, self.field_row_gap))
        return control

    def status(self, parent: tk.Misc, variable: tk.StringVar) -> None:
        label = tk.Label(parent, textvariable=variable, bg=COLORS["success_soft"], fg=COLORS["success"],
                         font=(FONT, 9), anchor="w", justify="left", padx=11, pady=7)
        label.pack(side="bottom", fill="x")
        label.bind("<Configure>", lambda event: label.configure(wraplength=max(1, event.width - 22)))

    def result_box(self, parent: tk.Misc) -> ResultText:
        header = ttk.Frame(parent, padding=(14, 9))
        header.pack(fill="x")
        ttk.Label(header, text="Resultado", style="Heading.TLabel").pack(side="left")
        self.export_button = ttk.Button(header, text="Exportar JSON", command=self.export_memory,
                                        state="disabled")
        self.export_button.pack(side="right")
        ttk.Separator(parent).pack(fill="x")
        text = ResultText(parent)
        scroll = ttk.Scrollbar(parent, command=text.yview)
        scroll.pack(side="right", fill="y")
        text.configure(yscrollcommand=scroll.set)
        text.pack(side="left", fill="both", expand=True)
        text.show_message("Os valores e a conferência por item aparecem aqui após o cálculo.")
        return text

    def load_example(self, values: dict[str, str], has_input: bool) -> bool:
        if self.app.busy:
            return False
        if has_input and not messagebox.askyesno(
            "Carregar exemplo", "Substituir os dados desta aba pelos dados de teste?", parent=self
        ):
            return False
        for name, value in values.items():
            self.vars[name].set(value)
        self.invalidate_result()
        self.result.show_message("Exemplo carregado. Os valores e percentuais são apenas para teste.")
        return True

    def invalidate_result(self) -> None:
        self.memory = None
        self.pending_calculation = None
        self.export_button.state(["disabled"])

    def operation_changed(self, *_args) -> None:
        if self.memory is None and self.pending_calculation is None:
            return
        self.invalidate_result()
        self.result.show_message("Os dados da operação mudaram. Calcule novamente.")
        self.vars["status"].set("Dados da operação atualizados.")

    def export_memory(self) -> None:
        if self.memory is None:
            messagebox.showinfo("Memória de cálculo", "Abra a aba do regime e conclua um cálculo para exportar.", parent=self)
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".json",
                                            initialfile="memoria-calculo.json", filetypes=(("JSON", "*.json"),))
        if path:
            try:
                Path(path).write_text(compact_json(self.memory), encoding="utf-8")
            except OSError:
                messagebox.showerror("Falha ao salvar", "Não foi possível gravar a memória no local escolhido.", parent=self)

    def lookup(self) -> None:
        dialog = tk.Toplevel(self)
        dialog.title("Consultar classificação por data")
        dialog.transient(self.app)
        form = ttk.Frame(dialog, padding=18)
        form.pack(fill="both", expand=True)
        day = tk.StringVar(value=self.vars["data"].get())
        code = tk.StringVar(value=self.vars["cclass"].get())
        self.field(form, "Data (AAAA-MM-DD)", day, 0, 0)
        self.field(form, "cClassTrib (6 dígitos)", code, 0, 1)
        kind = "regular" if isinstance(self, RegularTab) else "simples"
        document = self.vars["tpdoc"].get() if kind == "simples" else ""

        def search():
            try:
                date_value = parse_date(day.get()).isoformat()
                code_value = require_digits(code.get(), 6, "o cClassTrib")
            except ValueError as exc:
                messagebox.showwarning("Confira a consulta", str(exc), parent=dialog)
                return

            def show(value):
                if dialog.winfo_exists():
                    dialog.destroy()
                detail = compact_json(value) if value else "Nenhuma classificação ou atividade retornada."
                self.app.show_text(f"Classificação {code_value} em {date_value}", detail)

            self.app.run_task(lambda: self.app.services.classification(kind, code_value, date_value, document), show)

        ttk.Button(form, text="Consultar", command=search, style="Primary.TButton").grid(row=2, column=1, sticky="e", pady=4)

    def calculate_with(self, kind: str, payload: dict) -> None:
        if self.app.busy:
            messagebox.showinfo("Operação em andamento", "Aguarde a consulta atual.", parent=self)
            return
        self.invalidate_result()
        self.pending_calculation = payload
        self.result.show_message("Consultando o motor fiscal local…")
        self.vars["status"].set("Consultando o motor fiscal local…")

        def success(result):
            if self.pending_calculation is not payload:
                return
            self.pending_calculation = None
            response, versions = result
            items = [item for item in response.get("objetos") or () if isinstance(item, dict)] if isinstance(response, dict) else []
            states = [item.get("estadoItem", "") for item in items]
            summary = summarize_states(states)
            self.memory = {"regime": kind, "versaoInterface": APP_VERSION, "versoes": versions,
                           "situacao": summary, "entrada": payload, "resposta": response}
            self.export_button.state(["!disabled"])
            self.vars["status"].set("Exibindo resultado…")
            groups = result_groups(response, kind, versions, items, states, summary)
            self.result.reveal(groups, lambda: self.vars["status"].set(summary))

        def failure(message):
            if self.pending_calculation is not payload:
                return
            self.pending_calculation = None
            self.result.show_message(message, "warning")
            self.vars["status"].set("Cálculo indisponível.")

        self.app.run_task(lambda: self.app.services.calculate(kind, payload), success, failure)


def summarize_states(states: list[str]) -> str:
    if not states or any(state not in ("CALCULADO", "CALCULO_SIMULADO") for state in states):
        return "Revise os avisos e os itens retornados pelo motor."
    if "CALCULO_SIMULADO" in states:
        return "Simulação com alíquotas informadas."
    return "Cálculo concluído pelo motor fiscal."


def total_values(response, kind: str) -> dict[str, str]:
    if not isinstance(response, dict) or not isinstance(response.get("total"), dict):
        return {}
    total = response["total"]
    if kind == "regular":
        taxes = total.get("tribCalc") or {}
        vat = taxes.get("IBSCBSTot") or {}
        values = (("Base de IBS/CBS", vat.get("vBCIBSCBS")),
                  ("IBS", (vat.get("gIBS") or {}).get("vIBS")),
                  ("CBS", (vat.get("gCBS") or {}).get("vCBS")),
                  ("Imposto Seletivo", (taxes.get("ISTot") or {}).get("vIS")))
    else:
        values = (("Receita bruta", total.get("vRBSNtot")), ("Base de IBS/CBS", total.get("vBC")),
                  ("IBS", total.get("vIBSSNtot")), ("CBS", total.get("vCBSSNtot")),
                  ("Imposto Seletivo", total.get("totalIs")), ("Total dos tributos", total.get("totalTributos")))
    amounts = {}
    for label, value in values:
        try:
            amount = Decimal(str(value))
        except InvalidOperation:
            continue
        if amount.is_finite():
            amounts[label] = money(amount)
    return amounts


def format_totals(response, kind: str) -> list[str]:
    return [f"{label}: {amount}" for label, amount in total_values(response, kind).items()]


ITEM_STATUS = {
    "CALCULADO": "Calculado",
    "CALCULO_SIMULADO": "Simulado",
    "NAO_CALCULADO": "Sem cálculo",
    "NAO_IMPLEMENTADO": "Tratamento indisponível",
    "INCONSISTENCIA_ENTRADA": "Dados a conferir",
    "FALHA_TECNICA": "Falha técnica",
}


def result_groups(response, kind: str, versions: dict, items: list[dict],
                  states: list[str], summary: str) -> list[tuple[tuple[str, str], ...]]:
    all_calculated = bool(states) and all(state == "CALCULADO" for state in states)
    groups = [((summary + "\n", "success" if all_calculated else "warning"),)]
    amounts = total_values(response, kind)
    total = amounts.pop("Total dos tributos", None)
    if total is not None:
        groups.append((("Total dos tributos\n", "heading"), (total + "\n", "headline")))
    if amounts:
        rows = [("Valores da operação\n" if total is None else "Composição\n", "heading")]
        for name, amount in amounts.items():
            rows.extend(((name + "  ", ""), (amount + "\n", "value")))
        groups.append(tuple(rows))
    if items:
        details = [("Conferência por item\n", "heading")]
        for item, state in zip(items, states):
            details.append((f"Item {item.get('nObj', '—')} · {ITEM_STATUS.get(state, 'Sem situação disponível')}\n",
                            "item"))
            for error in item.get("erros") or ():
                if isinstance(error, dict):
                    reason = error.get("detail") or error.get("title") or error.get("code")
                    if reason:
                        details.append((f"{reason}\n", "muted"))
        groups.append(tuple(details))
    groups.append(((f"Base fiscal  {versions.get('base') or 'não informada'}\n", "muted"),))
    return groups


class RegularTab(BaseTab):
    help_text = (
        "Informe a data, a UF e o código do município de 7 dígitos. Para cada item, "
        "preencha o NCM ou NBS, o cClassTrib e a base de cálculo. Quantidade e unidade "
        "devem ser preenchidas juntas quando aplicáveis.\n\n"
        "A partir de 2027, informe as três alíquotas para simular. Clique em Adicionar item "
        "e, após incluir todos os itens, em Calcular operação.\n\n"
        "Use Carregar exemplo para testar com dados demonstrativos."
    )

    def __init__(self, parent: tk.Misc, app: App) -> None:
        super().__init__(parent, app, "Cálculo no regime regular", "CBS, IBS estadual, IBS municipal e Imposto Seletivo por item.")
        self.vars = {key: tk.StringVar(value=value) for key, value in {
            "data": date.today().isoformat(), "uf": "", "municipio": "", "ncm": "",
            "cclass": "", "base": "", "cbs": "", "ibs_uf": "", "ibs_mun": "",
            "quantidade": "", "unidade": "", "status": "Informe a operação e adicione os itens.",
        }.items()}
        self.items: list[dict[str, object]] = []
        self._build()
        for key in ("data", "uf", "municipio"):
            self.vars[key].trace_add("write", self.operation_changed)

    def _build(self) -> None:
        left, right = self.calculation_cards(self.use_example)
        form = ttk.Frame(left, padding=(14, 5, 6, 0))
        form.pack(fill="x")
        for column in range(4):
            form.columnconfigure(column, weight=1)
        self.field(form, "Data (AAAA-MM-DD)", self.vars["data"], 0, 0, 14)
        self.field(form, "UF", self.vars["uf"], 0, 1, 9, tuple("AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()))
        self.field(form, "Município (IBGE)", self.vars["municipio"], 0, 2, 14)
        self.field(form, "Unidade", self.vars["unidade"], 0, 3, 10)
        self.field(form, "NCM ou NBS", self.vars["ncm"], 1, 0, 14)
        self.field(form, "cClassTrib", self.vars["cclass"], 1, 1, 12)
        self.field(form, "Base de cálculo", self.vars["base"], 1, 2, 16)
        self.field(form, "Quantidade", self.vars["quantidade"], 1, 3, 12)
        self.rate_fields = (
            self.field(form, "CBS (%)", self.vars["cbs"], 2, 0, 12),
            self.field(form, "IBS estadual (%)", self.vars["ibs_uf"], 2, 1, 12),
            self.field(form, "IBS municipal (%)", self.vars["ibs_mun"], 2, 2, 12),
        )
        self.rate_hint = ttk.Label(form, style="Muted.TLabel")
        self.rate_hint.grid(row=6, column=0, columnspan=4, sticky="w", pady=(0, 4))
        self.vars["data"].trace_add("write", self.update_rates)
        self.update_rates()

        controls = ttk.Frame(left, padding=(14, 4))
        controls.pack(fill="x")
        ttk.Button(controls, text="Adicionar item", command=self.add_item).pack(side="left")
        self.remove_button = ttk.Button(controls, text="Remover selecionado", command=self.remove_items,
                                        state="disabled")
        self.remove_button.pack(side="left", padx=6)
        self.clear_button = ttk.Button(controls, text="Limpar itens", command=self.clear_items, state="disabled")
        self.clear_button.pack(side="left")

        actions = ttk.Frame(left, padding=(14, 8))
        actions.pack(side="bottom", fill="x")
        self.item_count = ttk.Label(actions, text="Nenhum item adicionado", style="Muted.TLabel")
        self.item_count.pack(side="left")
        ttk.Button(actions, text="Calcular operação", style="Primary.TButton", command=self.calculate).pack(side="right")

        table_area = ttk.Frame(left, padding=(14, 2, 14, 0))
        table_area.pack(fill="both", expand=True)
        self.table = ttk.Treeview(table_area, columns=("item", "ncm", "base", "cbs", "ibs"),
                                  show="headings", height=3)
        for key, label, width in (("item", "Item", 42), ("ncm", "NCM/NBS", 99), ("base", "Base", 110),
                                  ("cbs", "CBS", 77), ("ibs", "IBS", 77)):
            self.table.heading(key, text=label)
            self.table.column(key, width=width, minwidth=width, anchor="w", stretch=key != "item")
        scrollbar = ttk.Scrollbar(table_area, command=self.table.yview)
        scrollbar.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.update_selection)
        self.status(right, self.vars["status"])
        self.result = self.result_box(right)

    def update_rates(self, *_args) -> None:
        try:
            manual = parse_date(self.vars["data"].get()).year >= 2027
        except ValueError:
            manual = False
            hint = "Preencha uma data válida para definir as alíquotas."
        else:
            hint = ("Informe as três alíquotas para simular." if manual
                    else "Alíquotas da base fiscal para a data informada.")
        for field in self.rate_fields:
            field.state(["!disabled"] if manual else ["disabled"])
        self.rate_hint.configure(text=hint)

    def update_selection(self, _event=None) -> None:
        self.remove_button.state(["!disabled"] if self.table.selection() else ["disabled"])

    def use_example(self) -> None:
        has_input = bool(self.items) or any(self.vars[name].get() for name in REGULAR_EXAMPLE if name != "data")
        if self.load_example(REGULAR_EXAMPLE, has_input):
            self.items.clear()
            self.add_item()
            self.result.show_message("Exemplo carregado. Os valores e percentuais são apenas para teste.")
            self.vars["status"].set("Exemplo carregado. Clique em Calcular operação.")

    def add_item(self) -> None:
        if self.app.busy:
            return
        try:
            day = parse_date(self.vars["data"].get())
            classification = require_digits(self.vars["cclass"].get(), 6, "o cClassTrib")
            product = self.vars["ncm"].get().strip()
            if not re.fullmatch(r"[0-9]{8,9}", product):
                raise ValueError("Informe NCM com 8 dígitos ou NBS com 9 dígitos.")
            base = parse_number(self.vars["base"].get(), "a base de cálculo")
            item = {"numero": len(self.items) + 1, "ncm" if len(product) == 8 else "nbs": product,
                    "cClassTrib": classification, "cst": classification[:3], "baseCalculo": base}
            quantity, unit = self.vars["quantidade"].get().strip(), self.vars["unidade"].get().strip()
            if quantity or unit:
                if not unit:
                    raise ValueError("Informe a unidade para a quantidade.")
                amount = parse_number(quantity, "a quantidade")
                if not amount:
                    raise ValueError("A quantidade precisa ser maior que zero.")
                item.update(quantidade=amount, unidade=unit)
            if day.year >= 2027:
                rate_fields = (("cbs", "cbs", "a CBS"), ("ibs_uf", "ibsEstadual", "o IBS estadual"),
                               ("ibs_mun", "ibsMunicipal", "o IBS municipal"))
                item["aliquotasNominais"] = {
                    target: parse_number(self.vars[key].get(), label) for key, target, label in rate_fields
                }
        except ValueError as exc:
            messagebox.showwarning("Confira o item", str(exc), parent=self)
            return
        self.items.append(item)
        self.render_items()
        self.table.see(str(len(self.items)))

    def render_items(self) -> None:
        self.table.delete(*self.table.get_children())
        for number, item in enumerate(self.items, 1):
            item["numero"] = number
            rates = item.get("aliquotasNominais")
            self.table.insert("", "end", iid=str(number), values=(
                number, item.get("ncm", item.get("nbs")), money(item["baseCalculo"]),
                f'{rates["cbs"]:.2f}%' if rates else "Base fiscal",
                f'{rates["ibsEstadual"] + rates["ibsMunicipal"]:.2f}%' if rates else "Base fiscal"))
        self.item_count.configure(text=f"Itens adicionados: {len(self.items)}")
        self.clear_button.state(["!disabled"] if self.items else ["disabled"])
        self.update_selection()
        self.invalidate_result()
        self.result.show_message("Calcule a operação para atualizar o resultado.")
        self.vars["status"].set("Itens atualizados." if self.items else "Adicione os itens da operação.")

    def remove_items(self) -> None:
        if self.app.busy:
            return
        selected = set(self.table.selection())
        if selected:
            self.items[:] = [item for item in self.items if str(item["numero"]) not in selected]
            self.render_items()

    def clear_items(self) -> None:
        if self.app.busy:
            return
        self.items.clear()
        self.render_items()

    def calculate(self) -> None:
        if not self.items:
            messagebox.showwarning("Itens obrigatórios", "Adicione ao menos um item antes de calcular.")
            return
        try:
            day = parse_date(self.vars["data"].get())
            municipality = require_digits(self.vars["municipio"].get(), 7, "o município IBGE")
            uf = self.vars["uf"].get()
            if not uf:
                raise ValueError("Selecione a UF.")
            if any(("aliquotasNominais" in item) != (day.year >= 2027) for item in self.items):
                raise ValueError("A data mudou a regra de alíquotas. Refaça os itens para a data atual.")
        except ValueError as exc:
            messagebox.showwarning("Confira a operação", str(exc), parent=self)
            return
        payload = {"id": uuid.uuid4().hex, "versao": "1.0.0", "dhFatoGerador": f"{day}T00:00:00-03:00",
                   "municipio": int(municipality), "uf": uf, "itens": list(self.items)}
        self.calculate_with("regular", payload)


class SimpleTab(BaseTab):
    help_text = (
        "Preencha a data, o tipo de documento, o CRT, o código da atividade e o cClassTrib. "
        "Informe a base de cálculo e, quando aplicável, os percentuais de IBS e CBS e o "
        "valor do Imposto Seletivo em reais.\n\n"
        "Clique em Resultado ao lado de Imposto Seletivo. "
        "Use Carregar exemplo para preencher um caso demonstrativo."
    )

    def __init__(self, parent: tk.Misc, app: App) -> None:
        super().__init__(parent, app, "Cálculo no Simples Nacional", "CBS e IBS do Simples Nacional com identificação da atividade e do documento.")
        self.defaults = {
            "data": date.today().isoformat(), "tpdoc": "55", "crt": "1", "atividade": "", "cclass": "",
            "base": "", "ibs": "", "cbs": "", "is": "",
        }
        self.vars = {key: tk.StringVar(value=value) for key, value in self.defaults.items()}
        self.vars["status"] = tk.StringVar(value="Informe os dados da operação.")
        self._build()
        for key in self.defaults:
            self.vars[key].trace_add("write", self.operation_changed)

    def _build(self) -> None:
        left, right = self.calculation_cards(self.use_example)
        actions = ttk.Frame(left)
        actions.pack(side="bottom", fill="x", padx=16, pady=(0, 10))
        actions.columnconfigure(0, weight=1)
        self.field(actions, "Imposto Seletivo (R$)", self.vars["is"], 0, 0, 14)
        self.calculate_button = ttk.Button(actions, text="Resultado", style="Primary.TButton",
                                           command=self.calculate)
        self.calculate_button.grid(row=1, column=1, sticky="ew", pady=(0, self.field_row_gap))
        form = ttk.Frame(left)
        form.pack(side="top", fill="x", padx=16, pady=(8, 0))
        form.columnconfigure((0, 1), weight=1, uniform="field")
        self.field(form, "Data (AAAA-MM-DD)", self.vars["data"], 0, 0, 16)
        self.field(form, "Tipo de documento", self.vars["tpdoc"], 0, 1, 16, ("55", "65", "91"))
        self.field(form, "CRT", self.vars["crt"], 1, 0, 24, ("1", "2", "3 · IBS/CBS por fora"))
        self.field(form, "Código da atividade", self.vars["atividade"], 1, 1, 16)
        self.field(form, "cClassTrib", self.vars["cclass"], 2, 0, 16)
        self.field(form, "Base de cálculo", self.vars["base"], 2, 1, 16)
        self.field(form, "IBS do Simples (%)", self.vars["ibs"], 3, 0, 16)
        self.field(form, "CBS do Simples (%)", self.vars["cbs"], 3, 1, 16)
        self.status(right, self.vars["status"])
        self.result = self.result_box(right)

    def use_example(self) -> None:
        has_input = any(self.vars[name].get() != value for name, value in self.defaults.items())
        if self.load_example(SIMPLE_EXAMPLE, has_input):
            self.vars["status"].set("Exemplo carregado. Clique em Resultado.")

    def calculate(self) -> None:
        try:
            day = parse_date(self.vars["data"].get())
            classification = require_digits(self.vars["cclass"].get(), 6, "o cClassTrib")
            activity = require_digits(self.vars["atividade"].get(), 2, "o código da atividade")
            base = parse_number(self.vars["base"].get(), "a base de cálculo")
            is_value = parse_number(self.vars["is"].get(), "o Imposto Seletivo", optional=True)
            item = {"numero": 1, "cAtivSN": activity, "cClassTrib": classification,
                    "baseCalculo": str(base), "valorImpostoSeletivo": str(is_value)}
            for source, target, label in (("ibs", "pIBSSN", "o IBS"), ("cbs", "pCBSSN", "a CBS")):
                if self.vars[source].get().strip():
                    item[target] = str(parse_number(self.vars[source].get(), label))
        except ValueError as exc:
            messagebox.showwarning("Confira a operação", str(exc), parent=self)
            return
        crt = self.vars["crt"].get()[0]
        payload = {"id": uuid.uuid4().hex, "versao": "2.0.0", "data": str(day), "tpDoc": self.vars["tpdoc"].get(),
                   "CRT": crt, "itens": [item]}
        if crt == "3":
            payload["tpRegimeIBSCBS"] = "2"
        self.calculate_with("simples", payload)


class DanfseTab(BaseTab):
    help_text = (
        "Selecione o XML de uma NFS-e já emitida no padrão nacional, com até 5 MiB. "
        "Clique em Gerar PDF DANFSe e escolha onde salvar o documento.\n\n"
        "Clique em Limpar seleção para retirar o nome do arquivo da tela."
    )

    def __init__(self, parent: tk.Misc, app: App) -> None:
        super().__init__(parent, app, "Gerar DANFSe", "Selecione o XML da NFS-e nacional para gerar o PDF neste computador.")
        self.xml_path: Path | None = None
        self.file_name = tk.StringVar(value="Nenhum arquivo selecionado")
        self.status_var = tk.StringVar(value="Selecione um XML da NFS-e para começar.")
        self._build()

    def _build(self) -> None:
        self.columnconfigure((0, 1), weight=1)
        card = self.card(self)
        card.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.status(card, self.status_var)
        inner = ttk.Frame(card, padding=20)
        inner.pack(fill="x")
        ttk.Label(inner, text="Arquivo XML da NFS-e", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(inner, text="Padrão nacional · até 5 MiB", style="Muted.TLabel").pack(anchor="w", pady=(4, 12))
        file_row = ttk.Frame(inner)
        file_row.pack(fill="x")
        self.choose_button = ttk.Button(file_row, text="Escolher XML", command=self.choose_file)
        self.choose_button.pack(side="right")
        file_label = tk.Label(file_row, textvariable=self.file_name, bg=COLORS["accent_soft"],
                              fg=COLORS["accent"], font=(FONT, 9), padx=10, pady=8,
                              anchor="w", justify="left")
        file_label.pack(side="left", fill="x", expand=True, padx=(0, 8))
        file_label.bind("<Configure>", lambda event: file_label.configure(wraplength=max(1, event.width - 20)))
        actions = ttk.Frame(inner)
        actions.pack(fill="x", pady=(14, 0))
        self.clear_button = ttk.Button(actions, text="Limpar seleção", command=self.clear_selection)
        self.clear_button.pack(side="left")
        self.generate_button = ttk.Button(actions, text="Gerar PDF DANFSe", style="Primary.TButton",
                                          command=self.generate)
        self.generate_button.pack(side="right")
        self.update_file_controls()

    def choose_file(self) -> None:
        selected = filedialog.askopenfilename(title="Escolha o XML da NFS-e", parent=self, filetypes=(("XML", "*.xml"),))
        if selected:
            self.xml_path = Path(selected)
            self.file_name.set(self.xml_path.name)
            self.status_var.set("XML selecionado. Clique em Gerar PDF DANFSe.")
            self.update_file_controls()

    def clear_selection(self) -> None:
        self.xml_path = None
        self.file_name.set("Nenhum arquivo selecionado")
        self.status_var.set("Selecione um XML da NFS-e para começar.")
        self.update_file_controls()

    def update_file_controls(self, processing: bool = False) -> None:
        self.choose_button.state(["disabled"] if processing else ["!disabled"])
        action_state = ["disabled"] if processing or self.xml_path is None else ["!disabled"]
        self.clear_button.state(action_state)
        self.generate_button.state(action_state)

    def generate(self) -> None:
        path = self.xml_path
        if path is None:
            return
        if self.app.run_task(lambda: self.app.services.generate_pdf(path), self._save_pdf, self.generation_failed):
            self.update_file_controls(processing=True)
            self.status_var.set("Gerando o DANFSe neste computador…")

    def generation_failed(self, message: str) -> None:
        self.status_var.set(message)
        self.update_file_controls()

    def _save_pdf(self, response: bytes) -> None:
        output = filedialog.asksaveasfilename(title="Salvar DANFSe em PDF", parent=self,
                                              initialfile="DANFSe.pdf", defaultextension=".pdf",
                                              filetypes=(("PDF", "*.pdf"),))
        if output:
            try:
                Path(output).write_bytes(response)
                self.status_var.set("PDF salvo no local escolhido.")
            except OSError:
                self.status_var.set("Não foi possível gravar o PDF no local escolhido.")
        else:
            self.status_var.set("PDF recebido, mas o salvamento foi cancelado.")
        self.update_file_controls()


if __name__ == "__main__":
    App().mainloop()
