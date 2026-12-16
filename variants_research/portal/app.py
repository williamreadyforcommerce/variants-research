"""Portal conversacional local. Codex propone acciones; Python valida y ejecuta."""
import argparse
import json
import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from ..codex import Codex
from ..exports.audit import approve_unchanged, decide, refresh_plan, review_case, unchanged_products
from ..exports.status import LABELS
from ..exports.summary import summary_lines
from ..paths import PROJECT, portal_dir
from ..storage import atomic_json, read_json
from ..telemetry import Run, latest
from .assistant import interpret
from .commands import EXTERNAL_KINDS, command
from .locking import portal_lock
from .shortcuts import describe, shortcuts
from .state import relative, snapshot
from .terminal import Screen, busy, read_command

OUTCOMES = {0: "Operación completada; consulte los pendientes del catálogo por separado",
            2: "Terminado con productos sin resolver; el motivo aparece arriba",
            4: "Terminado sin usar cuota; los productos sin resolver aparecen arriba con su motivo",
            3: "Codex no está disponible; el avance quedó guardado y puede continuar más tarde",
            130: "Proceso interrumpido"}
HELP = ("  Pulsa el número de una opción: se ejecuta sin Enter. Las teclas no cambian de significado.",
        "  Escribe lo que quieres hacer. La IA usa archivos, avances y últimos turnos.",
        "  menú permite elegir sin IA; resultados muestra informes; estado refresca archivos.",
        "  Cada instrucción libre consume cuota. El historial local queda en runs/state/portal/.",
        "  XLSX: un single sin opciones. CSV: piloto configurado de 10–20 SKU.")
DECISIONS = {"v": "validated", "r": "rejected", "p": "pending"}


class Portal:
    def __init__(self, root=PROJECT, offline=False):
        self.root, self.offline = root, offline
        self.ui, self.engine = Screen(), None
        self.session = "modo local sin IA" if offline else "pendiente de comprobar"
        self.history = self._saved_history()
        # Acciones que se resuelven aquí; las demás lanzan el motor en otro proceso.
        self.local_actions = {"review_export": self._review_export, "metrics": self._show_metrics,
                              "status": self._show_status, "roadmap": self._show_roadmap,
                              "proposal": self._show_proposal, "result": self._show_result}

    def _saved_history(self):
        try:
            history = read_json(portal_dir(self.root / "runs") / "session.json")["history"]
        except (OSError, ValueError, KeyError, TypeError):
            return []
        if not isinstance(history, list):
            return []
        return [h for h in history[-8:] if isinstance(h, dict)
                and set(h) == {"role", "text"} and h["role"] in {"user", "assistant"}
                and isinstance(h["text"], str) and len(h["text"]) <= 4000]

    def connect(self):
        if self.offline:
            return
        self.engine = None
        try:
            with busy(self.ui, "Comprobando acceso de Codex (sin consulta al modelo)…"):
                self.engine = Codex()
            self.session = "sesión ChatGPT activa"
        except RuntimeError as exc:
            self.session = "no disponible"
            self.ui.say(f"  {exc}", "33")
            self.ui.say("  Inicie sesión con codex login y escriba sesión para reconectar.", "90")
            self.ui.say("  Si no está en PATH, use la ruta indicada por VARIANTS_CODEX_BIN.", "90")

    def remember(self, user, answer):
        self.history.extend([{"role": "user", "text": user[:4000]},
                             {"role": "assistant", "text": answer[:4000]}])
        self.history = self.history[-8:]
        atomic_json(portal_dir(self.root / "runs") / "session.json", {
            "updated_at": datetime.now(UTC).isoformat(), "history": self.history})

    # --- Acciones -----------------------------------------------------------------

    def execute(self, action):
        kind = action["kind"]
        if kind == "run_export_batch" and "batch_size" not in action and not action.get("all_pending"):
            action = self._batch_scope(action)
            if action is None:
                return None
        if kind in self.local_actions:
            return self.local_actions[kind](action)
        if kind == "brand" and not action.get("brand"):
            action = {**action, "brand": input("  Nombre de la marca › ").strip()}
        external = kind in EXTERNAL_KINDS
        if external and self.offline:
            raise ValueError("El modo local no realiza consultas externas. Reinicie sin --offline.")
        uses_ai = external and not action.get("local")
        assisted = kind in {"investigate_export", "run_mixed_pilot", "clarify_options", "run_export_batch"}
        if uses_ai and self.engine is None and not assisted:
            raise ValueError("Conecte la sesión de ChatGPT antes de investigar: escriba sesión.")
        args = command(action, self.root)
        self.ui.say("\n  03 EJECUCIÓN · " + action["label"], "97")
        if external:
            self.ui.say("  Investiga sin esperar a Codex; las revisiones usan cuota en segundo plano." if uses_ai and assisted else
                        "  Usa la cuota de Codex/ChatGPT y consulta fuentes externas." if uses_ai else
                        "  Consulta solo la web oficial de la marca. No usa Codex ni cuota.", "90")
        self.ui.say("  Ctrl+C interrumpe el proceso. La próxima apertura lee el estado persistido.\n", "90")
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        with busy(self.ui, "Motor en marcha…"):
            code = subprocess.run(args, cwd=self.root, env=env, shell=False, check=False).returncode
        outcome = OUTCOMES.get(code, f"Error del motor ({code})")
        self.ui.say("\n  04 RESULTADOS · " + outcome, "32" if code == 0 else "33")
        self.ui.say("  Escriba estado o resultados para consultar el avance.\n", "90")
        return outcome + " · " + action["label"]

    def _review_export(self, action):
        return self.review_results(self.root / action["input"])

    def _show_metrics(self, action):
        runs = latest(self.root / "runs", file=action["input"], limit=5)
        for run in runs:
            counts = run["counts"]
            self.ui.say(f"  {run['kind']} · {run['state']} · {run.get('elapsed_seconds', 'en curso')} s", "97")
            self.ui.say(f"  IA: {counts.get('ai_request_started', 0)} solicitudes CLI · "
                        f"visitas: {counts.get('page_visit_started', 0)} · bloqueos: {counts.get('blocks', 0)}", "90")
            self.ui.say(f"  Contadores: {counts}\n  Registro: {run['path']}", "90")
        if not runs:
            self.ui.say("  Todavía no hay corridas medidas para este archivo.", "90")
        return "Mediciones locales consultadas."

    def _show_status(self, _action):
        state, _ = snapshot(self.root)
        self.ui.panel(state, self.session)
        for run in state["runs"]:
            self.ui.say(f"  {run['path']} · {run['counts']} · marca {run['brand_status']}", "90")
        return "Panel actualizado."

    def _show_roadmap(self, _action):
        state, _ = snapshot(self.root)
        for line in state["roadmap"]:
            self.ui.say("  □ " + line, "90")
        return "Pendientes consultados en ROADMAP.md."

    def _show_proposal(self, action):
        path = self.root / action["report"]
        inventory = read_json(path.parent / "inventario.json", {})
        plan = (refresh_plan(Path(inventory["source"]), self.root / "runs")[2]
                if inventory.get("source") else read_json(path))
        for line in summary_lines(plan):
            self.ui.say(line, "97")
        return "Propuesta consultada; pendiente de validación."

    def _show_result(self, action):
        path = self.root / action["report"]
        report = read_json(path)
        for key in ("status", "reason", "error", "export_error", "rows", "file_rows", "csv"):
            if key in report:
                self.ui.say(f"  {key}: {report[key]}", "97")
        self.ui.say("  Informe: " + str(path), "90")
        return "Resultado consultado: " + str(report.get("status", "desconocido"))

    # --- Revisión guiada --------------------------------------------------------------

    def review_results(self, path):
        while True:
            listing = review_case(path, self.root / "runs")
            products = list(listing["products"].items())
            self._list_reviewable(listing["counts"], products)
            selected = input("  Número global del producto a revisar (Enter vuelve) › ").strip()
            if not selected:
                return "Revisión local cerrada; decisiones guardadas."
            if selected.casefold() == "s":
                self._approve_unchanged(path)
                continue
            if not selected.isdigit() or not 1 <= int(selected) <= len(products):
                self.ui.say("  Número de producto inválido.", "33")
                continue
            number = int(selected)
            case = review_case(path, self.root / "runs", product_number=number)
            self._show_case(case)
            choice = input("  [v] Validar · [r] Rechazar · [p] Dejar pendiente · "
                           "[i] Revalidar en web (usa cuota) · Enter omitir › ").strip().casefold()
            try:
                if choice == "i":
                    self.execute({"kind": "investigate_export", "input": relative(path, self.root),
                                  "slug": products[number - 1][0], "refresh": True,
                                  "label": "Revalidar el producto seleccionado desde revisión"})
                elif choice in DECISIONS:
                    self._decide(path, number, case["fingerprint"], choice)
            except ValueError as error:
                self.ui.say("  " + str(error), "33")

    def _approve_unchanged(self, path):
        """Muestra todos los productos afectados antes de pedir una única confirmación."""
        pending = unchanged_products(path, self.root / "runs")
        if not pending:
            self.ui.say("  No hay productos sin variantes publicadas por aprobar.", "33")
            return
        self.ui.say("\n  Estos productos se conservan como están. Cada enlace es su ficha oficial.", "97")
        for product in pending:
            self.ui.say(f"  - {product['title']}\n    {product['detail']}", "90")
        if input(f"  Escribe s para aprobar los {len(pending)} (Enter cancela) › ").strip().casefold() != "s":
            return
        result = approve_unchanged(path, self.root / "runs",
                                   {product["case_id"]: product["fingerprint"] for product in pending})
        self.ui.say("  Decisión guardada · " + str(result["status_counts"]), "32")

    def _decide(self, path, number, fingerprint, choice):
        note = input("  Motivo del rechazo › ").strip() if choice == "r" else "Revisión desde el portal"
        result = decide(path, self.root / "runs", product_number=number, decision=DECISIONS[choice],
                        fingerprint=fingerprint, note=note)
        self.ui.say("  Decisión guardada · " + str(result["status_counts"]), "32")

    def _list_reviewable(self, counts, products):
        self.ui.say("\n  REVISIÓN · " + str(counts), "97")
        numbered = list(enumerate((item for _, item in products), 1))
        candidates = [(i, item) for i, item in numbered if item["Status"] in {"researched", "needs_review"}]
        for number, item in (candidates or numbered)[:20]:
            self.ui.say(f"  {number}. {item['title']} · {LABELS[item['Status']]}", "90")
        unchanged = sum(item["Status"] == "no_variants" for _, item in numbered)
        if unchanged:
            self.ui.say(f"  [s] Aprobar juntos {unchanged} productos sin variantes publicadas", "36")

    def _show_case(self, case):
        self.ui.say("\n  Status: " + LABELS[case["Status"]], "97")
        self.ui.say("  Productos relacionados: " + ", ".join(case["slugs"]), "90")
        self.ui.say("  La decisión se aplica a todos los productos de este traslado o reorganización.", "90")
        if case.get("detail"):
            self.ui.say("  Resultado: " + case["detail"], "90")
        if case["reason"]:
            self.ui.say("  Motivo: " + case["reason"], "33")
        for label, rows in (("ORIGEN", case["before"]), ("PROPUESTA", case["proposed"])):
            self.ui.say("\n  " + label, "97")
            for row in rows:
                options = " · ".join(f"{row.get(f'Option {slot} Name', '')}: {row.get(f'Option {slot} Value', '')}"
                                     for slot in range(1, 4) if row.get(f"Option {slot} Name"))
                self.ui.say(f"  {row['Action'] or 'Pendiente'} | {row['Title']} | SKU {row['SKU']} | "
                            f"Ref {row['Part Numbers']} | {options}", "90")
        self.ui.say("\n  EVIDENCIA", "97")
        for fact in case["facts"]:
            self.ui.say("  " + json.dumps(fact, ensure_ascii=False), "90")
        for url in case["urls"]:
            self.ui.say("  " + url, "36")
        for filename in case["evidence"]:
            self.ui.say("  Informe: " + filename, "90")
        if not case["can_validate"]:
            self.ui.say("  Falta evidencia completa: este caso no puede validarse todavía.", "33")

    # --- Conversación -------------------------------------------------------------------

    def loop(self):
        self.connect()
        state, actions = snapshot(self.root)
        self.ui.panel(state, self.session)
        if self.history:
            self.ui.say("\n  Último paso: " + self.history[-1]["text"][:240], "90")
        while True:
            options = {option.key: option for option in shortcuts(state, actions)}
            self._show_shortcuts(options.values())
            message = read_command("  Tú › ", options.keys())
            if not message:
                continue
            if message.casefold() in {"salir", "exit", "quit", "0"}:
                return
            try:
                option = options.get(message)
                answer = self._run_shortcut(option) if option else self._respond(message)
                if answer is not None:
                    self.remember(option.label if option else message, answer)
                    state, actions = snapshot(self.root)
            except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
                self.ui.say("\n  Atención · " + str(exc) + "\n", "33")

    def _show_shortcuts(self, options):
        self.ui.say("\n  ¿Qué quieres hacer? Pulsa un número", "97")
        for option in options:
            self.ui.say(f"  [{option.key}] {describe(option)}", "97" if option.key == "1" else "36")
        self.ui.say("  También puedes escribir lo que necesitas y pulsar Enter, o ayuda.\n", "90")

    def _run_shortcut(self, option):
        if not option.actions:
            raise ValueError("Añade un export compatible en files/ para comenzar.")
        if option.key == "7":
            return self._menu(only_results=False)
        if len(option.actions) == 1:
            return self.execute(option.actions[0])
        files = {str(i): action for i, action in enumerate(option.actions[:9], 1)}
        for key, action in files.items():
            self.ui.say(f"  [{key}] {action['label']}", "97")
        choice = read_command("  ¿Qué archivo? (Enter vuelve) › ", files.keys())
        if not choice:
            return None
        if choice not in files:
            raise ValueError("Elija uno de los números mostrados.")
        return self.execute(files[choice])

    def _batch_scope(self, action):
        self.ui.say("\n  [1] Ejecutar todos los pendientes", "97")
        self.ui.say("  [2] Ejecutar un lote (20 por defecto)", "36")
        choice = read_command("  Alcance (Enter vuelve) › ", ("1", "2"))
        if not choice:
            return None
        if choice == "1":
            return {**action, "all_pending": True}
        if choice != "2":
            raise ValueError("Elige 1 para completo o 2 para lote.")
        amount = input("  Productos del lote [20] › ").strip() or "20"
        if not amount.isdecimal() or not 1 <= int(amount) <= 100000:
            raise ValueError("Escribe una cantidad entre 1 y 100000.")
        return {**action, "batch_size": int(amount)}

    def _respond(self, message):
        """Resultado que se recuerda, o None si no hubo ninguna acción."""
        text = message.casefold()
        if text in {"sesión", "sesion"}:
            self.connect()
            self.ui.say("  " + self.session)
            return None
        if text == "ayuda":
            for line in HELP:
                self.ui.say(line)
            return None
        if text in {"estado", "roadmap"}:
            return self.execute({"kind": "status" if text == "estado" else "roadmap"})
        if text in {"menú", "menu"}:
            self.ui.say("  Elige 1 sin IA o 2 con IA. Escribe resultados, estado, roadmap o salir.")
            return None
        if text == "resultados":
            return self._menu(only_results=True)
        if self.engine is None:
            self.ui.say("  Para instrucciones libres conecte la sesión. Puede usar menú, estado o roadmap.", "33")
            return None
        return self._converse(message)

    def _menu(self, *, only_results):
        _, actions = snapshot(self.root)
        choices = [action for action in actions.values()
                   if not only_results or action["kind"] in {"result", "proposal"}]
        if not choices:
            self.ui.say("  Todavía no hay informes vinculados a los archivos de files/.", "33")
            return None
        for i, action in enumerate(choices, 1):
            self.ui.say(f"  {i:>2}. {action['label']}", "97")
        selection = input("  Elige un número (Enter vuelve) › ").strip()
        if not selection:
            return None
        if not selection.isdigit() or not 1 <= int(selection) <= len(choices):
            raise ValueError("Elija uno de los números del menú.")
        return self.execute(choices[int(selection) - 1])

    def _converse(self, message):
        state, actions = snapshot(self.root)
        with (busy(self.ui, "02 INTENCIÓN · Codex está interpretando tu solicitud…"),
              Run(self.root / "runs", "portal_intent") as run):
            reply = interpret(self.engine, message, state, actions, self.history)
            action_input = actions.get(reply["action_id"], {}).get("input")
            if action_input:
                run.data["metadata"]["file"] = Path(action_input).name
        self.ui.say("\n  Guía › " + reply["message"], "97")
        key = reply["action_id"]
        if key == "chat":
            return reply["message"]
        action = dict(actions[key])
        if key == "brand":
            action["brand"] = reply["brand_name"]
        return self.execute(action)


def main(argv=None):
    cli = argparse.ArgumentParser(description="Portal de terminal Variants Research")
    cli.add_argument("--offline", action="store_true", help="Menú local sin IA ni consultas externas")
    cli.add_argument("--status", action="store_true", help="Mostrar inventario local y salir sin consultar IA")
    args = cli.parse_args(argv)
    try:
        if args.status:
            Portal(offline=True).execute({"kind": "status"})
            return 0
        with portal_lock(PROJECT):
            Portal(offline=args.offline).loop()
    except (KeyboardInterrupt, EOFError):
        print("\n  Portal cerrado. El estado local queda disponible para continuar.")
    except (OSError, RuntimeError) as exc:
        print("  " + str(exc), file=sys.stderr)
        return 2
    return 0
