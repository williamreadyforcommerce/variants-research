"""Portal conversacional local. Codex propone acciones; Python valida y ejecuta."""
import argparse
import json
import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from .locking import portal_lock
from .paths import PROJECT, portal_dir
from .portal_state import command, interpret, read_json, relative, snapshot
from .review import Codex
from .storage import atomic_json
from .terminal import Screen, busy

ROOT = PROJECT


class Portal:
    def __init__(self, root=ROOT, offline=False):
        self.root, self.offline = root, offline
        self.ui, self.engine = Screen(), None
        self.session = "modo local sin IA" if offline else "pendiente de comprobar"
        self.history = []
        try:
            session = portal_dir(root / "runs") / "session.json"
            if not session.is_file():
                session = root / "runs/portal/session.json"
            history = read_json(session)["history"]
            if isinstance(history, list):
                self.history = [h for h in history[-8:] if isinstance(h, dict)
                                and set(h) == {"role", "text"} and h["role"] in {"user", "assistant"}
                                and isinstance(h["text"], str) and len(h["text"]) <= 4000]
        except (OSError, ValueError, KeyError, TypeError):
            pass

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

    def execute(self, action):
        kind = action["kind"]
        if kind == "review_export":
            return self.review_results(self.root / action["input"])
        if kind == "metrics":
            from .telemetry import latest
            runs = latest(self.root / "runs", file=action["input"], limit=5)
            for run in runs:
                counts = run["counts"]
                self.ui.say(f"  {run['kind']} · {run['state']} · {run.get('elapsed_seconds', 'en curso')} s", "97")
                self.ui.say(f"  IA: {counts.get('ai_request_started', 0)} solicitudes CLI · visitas: {counts.get('page_visit_started', 0)} · bloqueos: {counts.get('blocks', 0)}", "90")
                self.ui.say(f"  Contadores: {counts}\n  Registro: {run['path']}", "90")
            if not runs:
                self.ui.say("  Todavía no hay corridas medidas para este archivo.", "90")
            return "Mediciones locales consultadas."
        if kind == "status":
            state, _ = snapshot(self.root)
            self.ui.panel(state, self.session)
            for run in state["runs"]:
                self.ui.say(f"  {run['path']} · {run['counts']} · marca {run['brand_status']}", "90")
            return "Panel actualizado."
        if kind == "roadmap":
            state, _ = snapshot(self.root)
            for line in state["roadmap"]:
                self.ui.say("  □ " + line, "90")
            return "Pendientes consultados en ROADMAP.md."
        if kind == "proposal":
            plan = read_json(self.root / action["report"])
            for key in ("source_products", "source_rows", "output_rows", "proposed", "review", "csv", "xlsx", "action_counts", "notice"):
                if key not in plan:
                    continue
                self.ui.say(f"  {key}: {plan[key]}", "97")
            self.ui.say("  Propuesta local para revisión · Slugs nuevos provisionales", "33")
            self.ui.say("  Plan: " + str(self.root / action["report"]), "90")
            self.ui.say("  Trazabilidad: " + str((self.root / action["report"]).with_name("cambios.json")), "90")
            return "Propuesta consultada; pendiente de validación."
        if kind == "result":
            report = read_json(self.root / action["report"])
            for key in ("status", "reason", "error", "export_error", "rows", "file_rows", "csv"):
                if key in report:
                    self.ui.say(f"  {key}: {report[key]}", "97")
            self.ui.say("  Informe: " + str(self.root / action["report"]), "90")
            return "Resultado consultado: " + str(report.get("status", "desconocido"))
        if kind == "brand" and not action.get("brand"):
            action = {**action, "brand": input("  Nombre de la marca › ").strip()}
        if self.offline and kind in {"research", "refresh", "pilot", "brand", "investigate_export", "run_mixed_pilot"}:
            raise ValueError("El modo local no realiza consultas externas. Reinicie sin --offline.")
        if kind in {"research", "refresh", "pilot", "brand", "investigate_export", "run_mixed_pilot"} and self.engine is None:
            raise ValueError("Conecte la sesión de ChatGPT antes de investigar: escriba sesión.")
        args = command(action, self.root)
        self.ui.say("\n  03 EJECUCIÓN · " + action["label"], "97")
        if kind in {"research", "refresh", "pilot", "brand", "investigate_export", "run_mixed_pilot"}:
            self.ui.say("  Usa la cuota de Codex/ChatGPT y consulta fuentes externas.", "90")
        self.ui.say("  Ctrl+C interrumpe el proceso. La próxima apertura lee el estado persistido.\n", "90")
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        with busy(self.ui, "Motor en marcha…"):
            result = subprocess.run(args, cwd=self.root, env=env, shell=False, check=False)
        outcome = {0: "Operación completada; consulte los pendientes del catálogo por separado", 2: "El producto solicitado requiere revisión; consulte el plan o el motivo del motor",
                   130: "Proceso interrumpido"}.get(result.returncode, f"Error del motor ({result.returncode})")
        self.ui.say("\n  04 RESULTADOS · " + outcome, "32" if result.returncode == 0 else "33")
        self.ui.say("  Escriba estado o resultados para consultar el avance.\n", "90")
        return outcome + " · " + action["label"]

    def review_results(self, path):
        from .audit import LABELS, decide, review_case
        while True:
            listing = review_case(path, self.root / "runs")
            products = list(listing["products"].items())
            self.ui.say("\n  REVISIÓN · " + str(listing["counts"]), "97")
            candidates = [(i, slug, item) for i, (slug, item) in enumerate(products, 1)
                          if item["Status"] in {"researched", "needs_review"}]
            if not candidates:
                candidates = [(i, slug, item) for i, (slug, item) in enumerate(products, 1)][:20]
            for number, _slug, item in candidates[:20]:
                self.ui.say(f"  {number}. {item['title']} · {LABELS[item['Status']]}", "90")
            selected = input("  Número global del producto a revisar (Enter vuelve) › ").strip()
            if not selected:
                return "Revisión local cerrada; decisiones guardadas."
            if not selected.isdigit() or not 1 <= int(selected) <= len(products):
                self.ui.say("  Número de producto inválido.", "33")
                continue
            case = review_case(path, self.root / "runs", product_number=int(selected))
            self.ui.say("\n  Status: " + LABELS[case["Status"]], "97")
            self.ui.say("  Productos relacionados: " + ", ".join(case["slugs"]), "90")
            self.ui.say("  La decisión se aplica a todos los productos de este traslado o reorganización.", "90")
            if case["reason"]:
                self.ui.say("  Motivo: " + case["reason"], "33")
            for label, rows in (("ORIGEN", case["before"]), ("PROPUESTA", case["proposed"])):
                self.ui.say("\n  " + label, "97")
                for row in rows:
                    options = " · ".join(f"{row.get(f'Option {slot} Name', '')}: {row.get(f'Option {slot} Value', '')}"
                                          for slot in range(1, 4) if row.get(f"Option {slot} Name"))
                    self.ui.say(f"  {row['Action'] or 'Pendiente'} | {row['Title']} | SKU {row['SKU']} | Ref {row['Part Numbers']} | {options}", "90")
            self.ui.say("\n  EVIDENCIA", "97")
            for fact in case["facts"]:
                self.ui.say("  " + json.dumps(fact, ensure_ascii=False), "90")
            for url in case["urls"]:
                self.ui.say("  " + url, "36")
            for filename in case["evidence"]:
                self.ui.say("  Informe: " + filename, "90")
            if not case["can_validate"]:
                self.ui.say("  Falta evidencia completa: este caso no puede validarse todavía.", "33")
            choice = input("  [v] Validar · [r] Rechazar · [p] Dejar pendiente · [i] Revalidar en web (usa cuota) · Enter omitir › ").strip().casefold()
            if choice == "i":
                try:
                    self.execute({"kind": "investigate_export", "input": relative(path, self.root),
                                  "slug": products[int(selected) - 1][0], "refresh": True,
                                  "label": "Revalidar el producto seleccionado desde revisión"})
                except ValueError as error:
                    self.ui.say("  " + str(error), "33")
                continue
            if choice not in {"v", "r", "p"}:
                continue
            note = input("  Motivo del rechazo › ").strip() if choice == "r" else "Revisión desde el portal"
            try:
                result = decide(path, self.root / "runs", product_number=int(selected),
                    decision={"v": "validated", "r": "rejected", "p": "pending"}[choice],
                    fingerprint=case["fingerprint"], note=note)
                self.ui.say("  Decisión guardada · " + str(result["status_counts"]), "32")
            except ValueError as error:
                self.ui.say("  " + str(error), "33")

    def loop(self):
        self.connect()
        self.ui.panel(snapshot(self.root)[0], self.session)
        if self.history:
            self.ui.say("  Último paso: " + self.history[-1]["text"][:240] + "\n", "90")
        while True:
            message = input("  Tú › ").strip()
            if not message:
                continue
            text = message.casefold()
            if text in {"salir", "exit", "quit", "0"}:
                return
            state, actions = snapshot(self.root)
            try:
                if text == "sesión" or text == "sesion":
                    self.connect()
                    self.ui.say("  " + self.session)
                    continue
                if text == "ayuda":
                    self.ui.say("  Escribe lo que quieres hacer. La IA usa archivos, avances y últimos turnos.")
                    self.ui.say("  menú permite elegir sin IA; resultados muestra informes; estado refresca archivos.")
                    self.ui.say("  Cada instrucción libre consume cuota. El historial local queda en runs/portal/.")
                    self.ui.say("  XLSX: un single sin opciones. CSV: piloto configurado de 10–20 SKU.")
                    continue
                if text in {"menú", "menu", "resultados"}:
                    choices = [(k, v) for k, v in actions.items()
                               if text != "resultados" or v["kind"] in {"result", "proposal"}]
                    if not choices:
                        self.ui.say("  Todavía no hay informes vinculados a los archivos de files/.", "33")
                        continue
                    for i, (_, action) in enumerate(choices, 1):
                        self.ui.say(f"  {i:>2}. {action['label']}", "97")
                    selection = input("  Elige un número (Enter vuelve) › ").strip()
                    if not selection:
                        continue
                    if not selection.isdigit() or not 1 <= int(selection) <= len(choices):
                        raise ValueError("Elija uno de los números del menú.")
                    key = choices[int(selection) - 1][0]
                    answer = self.execute(actions[key])
                elif text in {"estado", "roadmap"}:
                    answer = self.execute(actions["status" if text == "estado" else "roadmap"])
                elif self.engine:
                    with busy(self.ui, "02 INTENCIÓN · Codex está interpretando tu solicitud…"):
                        from .telemetry import Run
                        with Run(self.root / "runs", "portal_intent") as run:
                            reply = interpret(self.engine, message, state, actions, self.history)
                            action_input = actions.get(reply["action_id"], {}).get("input")
                            if action_input:
                                run.data["metadata"]["file"] = Path(action_input).name
                    self.ui.say("\n  Guía › " + reply["message"], "97")
                    key = reply["action_id"]
                    answer = reply["message"]
                    if key != "chat":
                        action = dict(actions[key])
                        if key == "brand":
                            action["brand"] = reply["brand_name"]
                        answer = self.execute(action)
                else:
                    self.ui.say("  Para instrucciones libres conecte la sesión. Puede usar menú, estado o roadmap.", "33")
                    continue
                self.remember(message, answer)
            except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
                self.ui.say("\n  Atención · " + str(exc) + "\n", "33")


def main(argv=None):
    cli = argparse.ArgumentParser(description="Portal de terminal Variants Research")
    cli.add_argument("--offline", action="store_true", help="Menú local sin IA ni consultas externas")
    cli.add_argument("--status", action="store_true", help="Mostrar inventario local y salir sin consultar IA")
    args = cli.parse_args(argv)
    try:
        if args.status:
            portal = Portal(offline=True)
            portal.execute({"kind": "status"})
            return 0
        with portal_lock(ROOT):
            Portal(offline=args.offline).loop()
    except (KeyboardInterrupt, EOFError):
        print("\n  Portal cerrado. El estado local queda disponible para continuar.")
    except (OSError, RuntimeError) as exc:
        print("  " + str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
