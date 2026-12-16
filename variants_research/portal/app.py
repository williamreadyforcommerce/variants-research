"""Portal conversacional local. Codex propone acciones; Python valida y ejecuta."""
import argparse
import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from ..codex import Codex
from ..exports.audit import approve_unchanged, decide, refresh_plan, review_case, unchanged_products
from ..exports.status import labelled
from ..exports.summary import detail_lines, summary_lines
from ..frame import GOOD, SOFT, TITLE, short
from ..paths import PROJECT, portal_dir, sheets_dir
from ..storage import atomic_json, read_json
from ..telemetry import Run, latest
from .assistant import interpret
from .commands import EXTERNAL_KINDS, command
from .locking import portal_lock
from .shortcuts import Shortcut, shortcuts
from .state import relative, snapshot
from .terminal import Screen, busy, read_command

HELP = ("revisar       Aprobar o rechazar un resultado", "",
        "resultados    Ver el último resumen", "",
        "detalle       Ver cada producto y su motivo", "",
        "abrir         Abrir la carpeta de los archivos", "",
        "estado        Ver el avance completo", "",
        "roadmap       Ver lo que sigue del proyecto", "",
        "sesión        Conectar de nuevo la IA", "",
        "salir         Cerrar el portal", "",
        ("· También puedes escribir lo que necesitas; esa consulta usa cuota.", SOFT))
EMPTY = "Todavía no hay resultados. Empieza con la opción 1 o 2."
FINISHED = {0: "Terminado", 2: "Terminado con productos por revisar", 3: "La IA no está disponible",
            4: "Terminado con productos por revisar", 130: "Detenido; el avance está guardado"}
BOARDS = {"run_export_batch"}  # muestran su propio progreso
REVIEWABLE = 12  # productos por pantalla
DECISIONS = {"v": "validated", "r": "rejected", "p": "pending"}


class Portal:
    def __init__(self, root=PROJECT, offline=False):
        self.root, self.offline = root, offline
        self.ui, self.engine = Screen(), None
        self.session = "modo local" if offline else "sin comprobar"
        self.history = self._saved_history()
        # Acciones que se resuelven aquí; las demás lanzan el motor en otro proceso.
        self.local_actions = {"review_export": self._review_export, "metrics": self._show_metrics,
                              "status": self._show_status, "roadmap": self._show_roadmap,
                              "proposal": self._show_proposal, "open": self._open_folder, "result": self._show_result}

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
            self.engine = Codex()
            self.session = "conectada"
        except RuntimeError as exc:
            self.session = "sin conexión"
            self.ui.warn(f"La IA no está conectada: {exc} La opción 1 funciona igual.")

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
        if kind not in BOARDS:
            self.ui.say("\n  Trabajando… Ctrl+C para detener.", SOFT)
        code = self._run(args)
        if code not in FINISHED:
            self.ui.warn(f"El proceso se cerró con un error ({code}). El avance está guardado.")
        return FINISHED.get(code, f"Error ({code})") + " · " + action["label"]

    def _run(self, args):
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        with subprocess.Popen(args, cwd=self.root, env=env, shell=False) as process:
            while True:
                try:
                    return process.wait()
                except KeyboardInterrupt:
                    continue  # el motor recibe la misma señal: guarda el avance y se cierra

    def _review_export(self, action):
        return self.review_results(self.root / action["input"])

    def _show_metrics(self, action):
        lines = []
        for run in latest(self.root / "runs", file=action["input"], limit=5):
            minutes, seconds = divmod(round(run.get("elapsed_seconds") or 0), 60)
            counts = run["counts"]
            lines += [(datetime.fromisoformat(run["started_at"]).astimezone().strftime("%d/%m/%Y %H:%M"), TITLE),
                      f"  {minutes} min {seconds} s · {counts.get('page_visit_started', 0)} páginas · "
                      f"{counts.get('ai_request_started', 0)} consultas a la IA", ""]
        self.ui.box("ÚLTIMAS CORRIDAS", lines[:-1] or ["Todavía no hay corridas de este archivo."])
        return "Mediciones consultadas."

    def _show_status(self, _action):
        self.ui.status(snapshot(self.root)[0], self.session)
        return "Estado consultado."

    def _show_roadmap(self, _action):
        state, _ = snapshot(self.root)
        steps = [line.replace("`", "").replace("**", "") for line in state["next"] or state["roadmap"][:5]]
        self.ui.box("LO QUE SIGUE", [line for step in steps for line in (step, "")][:-1] or ["✓ No queda nada pendiente."])
        return "Pendientes consultados."

    def _show_proposal(self, action):
        path = self.root / action["report"]
        inventory = read_json(path.parent / "inventario.json", {})
        plan = (refresh_plan(Path(inventory["source"]), self.root / "runs")[2]
                if inventory.get("source") else read_json(path))
        if action.get("detail"):
            self.ui.box("DETALLE", detail_lines(plan))
        else:
            self.ui.box("RESULTADO", summary_lines(plan))
        return "Resultado consultado."

    def _show_result(self, action):
        report = read_json(self.root / action["report"])
        confirmed = report.get("status") == "confirmed"
        reason = report.get("reason") or report.get("error") or ""
        self.ui.box("RESULTADO", ["✓ Con variantes demostradas" if confirmed else "! Por revisar",
                                  *(["", short(reason, 240)] if reason and not confirmed else [])])
        return "Resultado consultado: " + str(report.get("status", "desconocido"))

    def _open_folder(self, action):
        folder = sheets_dir((self.root / action["report"]).parent)
        if hasattr(os, "startfile"):
            os.startfile(folder)
            self.ui.say("\n  ✓ Carpeta abierta.\n", GOOD)
        else:
            self.ui.say(str(folder))
        return "Carpeta abierta."

    # --- Revisión guiada --------------------------------------------------------------

    def review_results(self, path):
        while True:
            listing = review_case(path, self.root / "runs")
            products = list(listing["products"].items())
            self._list_reviewable(products)
            selected = input("  Número del producto (Enter vuelve) › ").strip()
            if not selected:
                return "Revisión local cerrada; decisiones guardadas."
            if selected.casefold() == "s":
                self._approve_unchanged(path)
                continue
            if not selected.isdigit() or not 1 <= int(selected) <= len(products):
                self.ui.warn("Ese número no está en la lista.")
                continue
            number = int(selected)
            case = review_case(path, self.root / "runs", product_number=number)
            self._show_case(case)
            choice = input("  v aprobar · r rechazar · p dejar pendiente · "
                           "i volver a investigar · Enter vuelve › ").strip().casefold()
            try:
                if choice == "i":
                    self.execute({"kind": "investigate_export", "input": relative(path, self.root),
                                  "slug": products[number - 1][0], "refresh": True,
                                  "label": "Revalidar el producto seleccionado desde revisión"})
                elif choice in DECISIONS:
                    self._decide(path, number, case["fingerprint"], choice)
            except ValueError as error:
                self.ui.warn(str(error))

    def _approve_unchanged(self, path):
        """Muestra todos los productos afectados antes de pedir una única confirmación."""
        pending = unchanged_products(path, self.root / "runs")
        if not pending:
            self.ui.warn("No hay productos por aprobar juntos.")
            return
        self.ui.box("SE CONSERVAN COMO ESTÁN", ["=  " + short(product["title"], 58) for product in pending])
        if input(f"  Escribe s para aprobar los {len(pending)} (Enter cancela) › ").strip().casefold() != "s":
            return
        approve_unchanged(path, self.root / "runs",
                          {product["case_id"]: product["fingerprint"] for product in pending})
        self.ui.say("\n  ✓ Decisión guardada.\n", GOOD)

    def _decide(self, path, number, fingerprint, choice):
        note = input("  Motivo del rechazo › ").strip() if choice == "r" else "Revisión desde el portal"
        decide(path, self.root / "runs", product_number=number, decision=DECISIONS[choice],
               fingerprint=fingerprint, note=note)
        self.ui.say("\n  ✓ Decisión guardada.\n", GOOD)

    def _list_reviewable(self, products):
        numbered = list(enumerate((item for _, item in products), 1))
        candidates = [(i, item) for i, item in numbered if item["Status"] in {"researched", "needs_review"}]
        candidates.sort(key=lambda pair: pair[1]["Status"] != "needs_review")
        lines = []
        for number, item in (candidates or numbered)[:REVIEWABLE]:
            lines += [(f"{number:>3}   {short(item['title'], 56)}", TITLE), "      " + labelled(item["Status"]), ""]
        if len(candidates) > REVIEWABLE:
            lines += [f"· Y {len(candidates) - REVIEWABLE} más. Puedes escribir el número de cualquier producto.", ""]
        unchanged = sum(item["Status"] == "no_variants" for _, item in numbered)
        if unchanged:
            lines.append(f"[ s ]   Aprobar juntos {unchanged} sin variantes publicadas")
        self.ui.box("REVISAR", lines)

    def _show_case(self, case):
        lines = [labelled(case["Status"])]
        if note := case["reason"] or case.get("detail"):
            lines += ["", short(note.split(" https://")[0], 240)]
        if len(case["slugs"]) > 1:
            lines += ["", f"! La decisión se aplica a {len(case['slugs'])} productos relacionados."]
        for label, rows in (("AHORA", case["before"]), ("PROPUESTA", case["proposed"])):
            lines += ["", label]
            for row in rows:
                options = " · ".join(row[f"Option {slot} Name"] + ": " + row.get(f"Option {slot} Value", "")
                                     for slot in range(1, 4) if row.get(f"Option {slot} Name"))
                lines += ["", (short(row["Title"]), TITLE),
                          "  " + " · ".join(filter(None, [row["Part Numbers"], options, row["Action"]]))]
        if not case["can_validate"]:
            lines += ["", "! Falta evidencia: todavía no se puede aprobar."]
        self.ui.box("PRODUCTO", lines)
        # Fuera del marco, los enlaces quedan enteros y se pueden abrir.
        for url in case["urls"]:
            self.ui.say(url)

    # --- Conversación -------------------------------------------------------------------

    def loop(self):
        self.ui.clear()
        self.connect()
        show = True
        while True:
            if show:
                state, actions = snapshot(self.root)
                options = {option.key: option for option in shortcuts(state, actions)}
                self.ui.home(state, options.values())
            message = read_command("  › ", options.keys())
            if not message:
                show = False
                continue
            if message.casefold() in {"salir", "exit", "quit", "0"}:
                return
            try:
                option = options.get(message)
                answer = self._run_shortcut(option) if option else self._respond(message)
                show = option is not None or message.casefold() in {"menú", "menu", "revisar", "aprobar"}
                if answer is not None:
                    self.remember(option.label if option else message, answer)
            except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
                show = False
                self.ui.warn(str(exc))

    def _run_shortcut(self, option):
        if not option.actions:
            raise ValueError("Añade un archivo compatible en la carpeta files para empezar.")
        if len(option.actions) == 1:
            return self.execute(option.actions[0])
        files = {str(i): action for i, action in enumerate(option.actions[:9], 1)}
        self.ui.box("¿QUÉ ARCHIVO?", [line for key, action in files.items() for line in
                                      ((f"[ {key} ]   {_file_name(action)}", TITLE), "")][:-1])
        choice = read_command("  Número (Enter vuelve) › ", files.keys())
        if not choice:
            return None
        if choice not in files:
            raise ValueError("Elige uno de los números mostrados.")
        return self.execute(files[choice])

    def _batch_scope(self, action):
        self.ui.box("¿CUÁNTOS PRODUCTOS?", [("[ 1 ]   Todos los pendientes", TITLE), "",
                                            ("[ 2 ]   Un lote", TITLE)])
        choice = read_command("  Número (Enter vuelve) › ", ("1", "2"))
        if not choice:
            return None
        if choice == "1":
            return {**action, "all_pending": True}
        if choice != "2":
            raise ValueError("Elige 1 para completo o 2 para lote.")
        amount = input("  ¿Cuántos? [20] › ").strip() or "20"
        if not amount.isdecimal() or not 1 <= int(amount) <= 100000:
            raise ValueError("Escribe una cantidad entre 1 y 100000.")
        return {**action, "batch_size": int(amount)}

    def _respond(self, message):
        """Resultado que se recuerda, o None si no hubo ninguna acción."""
        text = message.casefold()
        if text in {"sesión", "sesion"}:
            self.connect()
            self.ui.say("IA: " + self.session)
            return None
        if text == "ayuda":
            self.ui.box("AYUDA", HELP)
            return None
        if text in {"menú", "menu"}:
            return None
        if text in {"estado", "roadmap"}:
            return self.execute({"kind": "status" if text == "estado" else "roadmap"})
        if text in {"revisar", "aprobar"}:
            return self._choose("Revisar resultados", "review_export:")
        if text in {"resultados", "detalle", "abrir"}:
            changes = {"resultados": {}, "detalle": {"detail": True}, "abrir": {"kind": "open"}}[text]
            return self._choose("Ver resultados", "proposal:", "result:", **changes)
        if self.engine is None:
            raise ValueError("Para escribir con tus palabras hace falta la IA. Escribe ayuda para ver las opciones.")
        return self._converse(message)

    def _choose(self, label, *prefixes, **changes):
        """Acción del primer tipo disponible; solo pregunta si hay varios archivos."""
        state, actions = snapshot(self.root)
        names = {str(entry["number"]): entry["path"] for entry in state["files"]}
        for prefix in prefixes:
            found = [{**action, "file": names.get(key.removeprefix(prefix), ""), **changes}
                     for key, action in actions.items() if key.startswith(prefix)]
            if found:
                return self._run_shortcut(Shortcut("", label, found))
        raise ValueError(EMPTY)

    def _converse(self, message):
        state, actions = snapshot(self.root)
        with (busy("UN MOMENTO", "Entendiendo tu solicitud"),
              Run(self.root / "runs", "portal_intent") as run):
            reply = interpret(self.engine, message, state, actions, self.history)
            action_input = actions.get(reply["action_id"], {}).get("input")
            if action_input:
                run.data["metadata"]["file"] = Path(action_input).name
        self.ui.box("RESPUESTA", [reply["message"]])
        key = reply["action_id"]
        if key == "chat":
            return reply["message"]
        action = dict(actions[key])
        if key == "brand":
            action["brand"] = reply["brand_name"]
        return self.execute(action)


def _file_name(action):
    return Path(action.get("input") or action.get("file") or action["label"]).name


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
        print("\n  Portal cerrado. Tu avance está guardado.\n")
    except (OSError, RuntimeError) as exc:
        print("  " + str(exc), file=sys.stderr)
        return 2
    return 0
