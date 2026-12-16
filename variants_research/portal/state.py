"""Fotografía del proyecto: archivos, informes, corridas y acciones disponibles."""
import csv
import json
import sqlite3
from contextlib import closing
from functools import cached_property
from zipfile import BadZipFile

from openpyxl import load_workbook

from ..catalog import digest, local_sample
from ..exports.evidence import evidence_reports
from ..exports.families import apply_evidence, read_export
from ..exports.inventory import MAX_REFERENCES, child_indexes, pilot_candidates
from ..exports.outcomes import AWAITING, access_failed
from ..exports.pilot import FINISHED, NEEDS_AI
from ..exports.workflow import inspect_local
from ..paths import PROJECT, cache_dir, evidence_dir, evidence_files
from ..research.trial import read_one
from ..review import validate
from ..storage import read_json

FILE_ERRORS = (OSError, ValueError, TypeError, KeyError, csv.Error, BadZipFile)
COUNTS = ("products", "singles", "parents", "children", "eligible", "blocked")


def relative(path, root):
    return path.resolve().relative_to(root.resolve()).as_posix()


def snapshot(root=PROJECT):
    """Lee archivos y estado sin iniciar navegadores, IA ni escrituras en SQLite."""
    return _Snapshot(root).build()


def _read_only(path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


class _Snapshot:
    """Reúne estado y acciones. El orden de registro fija la numeración del menú."""

    def __init__(self, root):
        self.root, self.runs = root, root / "runs"
        self.state = {"files": [], "runs": [], "reports": [], "brands": [], "warnings": [], "roadmap": [], "next": []}
        self.actions = {}
        self.reports = []

    def build(self):
        self._action("status", "status", "Actualizar el panel")
        self._action("roadmap", "roadmap", "Ver lo pendiente del roadmap")
        self._action("demo", "demo", "Ejecutar la demostración local de 15 productos")
        self._action("brand", "brand", "Comprobar una marca por nombre")
        self._saved_reports()
        profile = self._profile()
        for path in sorted((self.root / "files").glob("*"), key=lambda p: p.name.casefold()):
            if path.is_file() and path.suffix.lower() in {".xlsx", ".csv"}:
                self._file(path, profile)
        self._batches()
        self._brands()
        self._roadmap()
        return self.state, self.actions

    def _action(self, key, kind, label, **details):
        self.actions[key] = {"kind": kind, "label": label, **details}

    def _warn(self, message):
        self.state["warnings"].append(message)

    @cached_property
    def _evidence(self):
        """Referencias ya acreditadas; se leen una sola vez por fotografía."""
        return {(report["brand"].casefold(), ref) for report in evidence_reports(self.runs)
                for ref in report["variants"]}

    # --- Estado general ---------------------------------------------------------

    def _saved_reports(self):
        for path in evidence_files(self.runs):
            try:
                report = read_json(path)
                if not isinstance(report, dict):
                    raise ValueError("Informe sin estructura de objeto")
                name = relative(path, self.root)
                self.reports.append((name, report))
                self.state["reports"].append({"path": name, "status": report.get("status", "review"),
                                              "brand": report.get("product", {}).get("Brands", "")})
                self._action(f"report:{len(self.reports)}", "result", f"Ver informe guardado {name}", report=name)
            except (OSError, ValueError, TypeError, AttributeError) as exc:
                self._warn(f"Informe ilegible {relative(path, self.root)}: {exc}")

    def _profile(self):
        try:
            return read_json(self.root / "local" / "profile.json", None)
        except (ValueError, OSError) as exc:
            self._warn(f"Perfil local ilegible: {exc}")
            return None

    def _batches(self):
        for path in sorted((self.runs / "batches").glob("*/estado.sqlite3")):
            try:
                with _read_only(path) as db:
                    counts = dict(db.execute("SELECT status,count(*) FROM products GROUP BY status"))
                    has_brand = db.execute("SELECT 1 FROM sqlite_master WHERE name='brand_validation'").fetchone()
                    row = (db.execute("SELECT status FROM brand_validation ORDER BY id DESC LIMIT 1").fetchone()
                           if has_brand else None)
                self.state["runs"].append({"path": relative(path, self.root), "counts": counts,
                                           "brand_status": row[0] if row else "sin comprobar"})
            except sqlite3.Error as exc:
                self._warn(f"No se pudo leer {relative(path, self.root)}: {exc}")

    def _brands(self):
        discovery = cache_dir(self.runs) / "discovery.sqlite3"
        if not discovery.is_file():
            return
        try:
            with _read_only(discovery) as db:
                if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inspections'").fetchone():
                    return
                for brand, report, stamp in db.execute(
                        "SELECT brand,report,created_at FROM inspections ORDER BY rowid DESC LIMIT 8"):
                    self.state["brands"].append(
                        {"brand": brand, "status": json.loads(report).get("status"), "checked_at": stamp})
        except (sqlite3.Error, ValueError, AttributeError) as exc:
            self._warn(f"Historial de marcas ilegible: {exc}")

    def _roadmap(self):
        try:
            text = (self.root / "docs" / "ROADMAP.md").read_text(encoding="utf-8")
            self.state["roadmap"] = [line[6:] for line in text.splitlines() if line.startswith("- [ ] ")]
            following = text.partition("**Orden de lo que sigue.**")[2].partition("\n## ")[0]
            self.state["next"] = [line for line in following.splitlines() if line[:1].isdigit()]
        except OSError:
            self._warn("ROADMAP.md no disponible")

    # --- Archivos de files/ -------------------------------------------------------

    def _file(self, path, profile):
        number = len(self.state["files"]) + 1
        entry = {"number": number, "path": relative(path, self.root), "rows": 0,
                 "brands": [], "capability": "", "status": "pendiente"}
        try:
            if path.suffix.lower() == ".xlsx":
                self._xlsx(path, entry)
            else:
                self._csv(path, entry, profile)
        except (*FILE_ERRORS, EOFError) as exc:
            entry["capability"] = f"Revisar archivo: {exc}"
        try:
            self._mixed_export(path, entry)
        except FILE_ERRORS:
            pass  # Otros formatos conservan las acciones y el diagnóstico del lector anterior.
        self.state["files"].append(entry)

    def _csv(self, path, entry, profile):
        delimiter = profile.get("delimiter", ",") if isinstance(profile, dict) else ","
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.reader(stream, delimiter=delimiter, strict=True)
            next(rows, None)
            entry["rows"] = sum(1 for row in rows if any(row))
        if not isinstance(profile, dict):
            entry["capability"] = "Requiere local/profile.json y selección fija de 10–20 SKU"
            return
        selected = profile.get("pilot_skus", [])
        limit = len(selected) if isinstance(selected, list) else 0
        brand = profile.get("brand", "")
        local_sample(path, brand, limit, profile)
        if profile.get("reviewer") != "codex-chatgpt":
            raise ValueError("El perfil requiere reviewer=codex-chatgpt")
        entry.update(brands=[brand], capability=f"Piloto configurado: {limit} productos")
        self._action(f"pilot:{entry['number']}", "pilot",
                     f"Ejecutar / reanudar el piloto del archivo {entry['number']}",
                     input=entry["path"], brand=brand, limit=limit)

    def _xlsx(self, path, entry):
        records = self._xlsx_records(path, entry)
        try:
            item = read_one(path)
        except ValueError as exc:
            entry["capability"] = f"Requiere preparación: {exc}"
            if any(r.get("Option 1 Name") or r.get("Option 1 Value") for r in records):
                entry["capability"] = ("Familia con opciones: requiere informe confirmado para completar CSV; "
                                       "investigación de familias pendiente")
            self._family_evidence(path, entry, records)
        else:
            self._single_product(entry, item)

    @staticmethod
    def _xlsx_records(path, entry):
        book = load_workbook(path, read_only=True)
        try:
            sheet = book.active
            sheet.reset_dimensions()
            rows = sheet.iter_rows(values_only=True)
            headers = list(next(rows, ()))
            brand_col = headers.index("Brands") if headers.count("Brands") == 1 else None
            brands, records = set(), []
            for row in rows:
                if any(v is not None for v in row):
                    entry["rows"] += 1
                    records.append(dict(zip(headers, row, strict=False)))
                    if brand_col is not None and brand_col < len(row) and row[brand_col]:
                        brands.add(str(row[brand_col]))
            entry["brands"] = sorted(brands)[:20]
            return records
        finally:
            book.close()

    def _family_evidence(self, path, entry, records):
        """Una familia existente puede aprovechar evidencia aunque no sea elegible
        para el ensayo de un single. Nunca se investiga como lote."""
        parts = {r.get("Part Numbers") for r in records if r.get("Part Numbers")}
        for name, report in self.reports:
            evidence = report.get("evidence", {})
            if (report.get("status") != "confirmed" or not isinstance(evidence, dict)
                    or evidence.get("brand") not in entry["brands"] or evidence.get("part") not in parts):
                continue
            number = entry["number"]
            try:
                status, _, variants = validate(evidence, report.get("decision"))
                if status != "confirmed":
                    continue
                entry["status"] = "evidencia previa vinculada"
                entry["verified_references"] = len(parts & {ref for ref, _ in variants})
                entry["report"] = name
                self._action(f"result:{number}", "result", f"Ver la evidencia vinculada al archivo {number}",
                             report=name)
                apply_evidence(read_export(path, {}), {}, evidence, variants, name)
            except (ValueError, KeyError, TypeError, AttributeError) as error:
                entry["capability"] = f"Evidencia disponible; preparar estructura para exportar: {error}"
            else:
                entry["capability"] = "Familia compatible con exportación desde evidencia guardada"
                self._action(f"export:{number}", "export",
                             f"Completar el CSV del archivo {number} con evidencia guardada",
                             input=entry["path"], report=name)
            return

    def _single_product(self, entry, item):
        number, source = entry["number"], entry["path"]
        entry["capability"] = "Ensayo individual XLSX"
        report_path = evidence_dir(self.runs, digest(item)[:16]) / "informe.json"
        report = read_json(report_path, None)
        # La identidad completa debe coincidir, no solo el nombre del archivo.
        if isinstance(report, dict) and report.get("product") == item:
            entry["status"] = report.get("status", "review")
            entry["reason"] = report.get("reason") or report.get("error", "")
            entry["report"] = relative(report_path, self.root)
            self._action(f"result:{number}", "result", f"Ver el resultado del archivo {number}",
                         report=entry["report"])
        if entry["status"] == "confirmed":
            self._action(f"export:{number}", "export",
                         f"Reconstruir el CSV del archivo {number} con evidencia guardada",
                         input=source, report=entry["report"])
        else:
            self._action(f"research:{number}", "research",
                         f"Investigar / retomar el archivo {number} con caché vigente", input=source)
        self._action(f"refresh:{number}", "refresh",
                     f"Revalidar explícitamente las páginas del archivo {number}", input=source)

    # --- Exports mixtos -------------------------------------------------------------

    def _mixed_export(self, path, entry):
        number, source = entry["number"], entry["path"]
        for local, label in ((True, "sin IA"), (False, "con IA asistente")):
            self._action(f"batch_{'local' if local else 'assisted'}:{number}", "run_export_batch",
                         f"Ejecutar script {label} para el archivo {number}; elegir alcance",
                         input=source, local=local)
        frame, info, folder = inspect_local(path, self.runs)
        entry["brands"] = [brand for brand in info["brands"] if brand != "sin resolver"]
        entry["export_counts"] = {k: info[k] for k in COUNTS}
        entry["capability"] = ("Export mixto: inspeccionar, reconstruir con evidencia "
                               "o investigar el siguiente producto")
        entry["optimization"] = info["optimization"]
        entry["status_counts"] = info["status_counts"]
        for kind, label in (
            ("review_export", f"Revisar resultados y evidencia del archivo {number}; validación o rechazo explícitos"),
            ("metrics", f"Ver duración, páginas, consultas de IA y caché de las corridas del archivo {number}"),
            ("inspect_export", f"Inspeccionar y guardar inventario del archivo {number} sin IA"),
            ("reconcile_export", f"Preparar propuesta del archivo {number} conservando datos y usando informes guardados"),
        ):
            self._action(f"{kind}:{number}", kind, label, input=source)
        self._pilots(entry, frame, info, folder)
        progress = read_json(folder / "progreso.json", {})
        if progress:
            entry["research_attempts"] = len(progress)
        self._proposal(entry, folder / "plan.json")
        self._next_products(entry, info, folder, progress)

    def _pilots(self, entry, frame, info, folder):
        number = entry["number"]
        eligible = pilot_candidates(frame, info)
        if len(eligible) >= 10 and len({g["brand"] for g in eligible}) == 1:
            size = min(12, len(eligible))
            self._action(f"prepare_pilot:{number}", "prepare_mixed_pilot",
                         f"Preparar muestra técnica fija de {size} productos del archivo {number}, "
                         "sin investigar todavía", input=entry["path"], size=size)
        manifests = sorted(p for p in folder.glob("piloto-*.json") if not p.name.endswith(".progress.json"))
        for position, manifest in enumerate(manifests, 1):
            data = read_json(manifest)
            size, progress = data["size"], read_json(manifest.with_suffix(".progress.json"), {})
            states = [progress.get(slug, {}).get("state") for slug in data["slugs"]]
            remaining = sum(state not in FINISHED for state in states)
            untried = sum(state not in FINISHED | {NEEDS_AI} for state in states)
            self._action(f"run_pilot:{number}:{position}", "run_mixed_pilot",
                         f"Ejecutar o reanudar muestra técnica {position} de {size} productos "
                         f"del archivo {number}; usa cuota",
                         input=entry["path"], manifest=relative(manifest, self.root), size=size,
                         remaining=remaining)
            if untried:
                self._action(f"run_pilot_local:{number}:{position}", "run_mixed_pilot",
                             f"Ejecutar sin IA la muestra técnica {position} del archivo {number}; no usa cuota",
                             input=entry["path"], manifest=relative(manifest, self.root), size=size,
                             remaining=untried, local=True)
        if manifests:
            entry["pilot_samples"] = len(manifests)

    def _proposal(self, entry, path):
        plan = read_json(path, None)
        if plan is None:
            return
        entry["proposal"] = {k: plan[k] for k in ("proposed", "review", "output_rows")}
        entry["plan"] = relative(path, self.root)
        groups = sum(plan.get(kind, {}).get("pending", 0) for kind in ("option_names", "option_merges"))
        products = plan.get("grouping", {}).get("pending", 0)
        titles = plan.get("title_reviews", {}).get("pending", 0)
        if groups or products or titles:
            self._action(f"clarify_options:{entry['number']}", "clarify_options",
                         f"Revisar con Codex la agrupación y los nombres de opción del archivo {entry['number']}; "
                         "usa cuota en segundo plano", input=entry["path"], groups=groups, products=products, titles=titles)
        self._action(f"proposal:{entry['number']}", "proposal",
                     f"Ver propuesta y trazabilidad del archivo {entry['number']}", report=entry["plan"])

    def _next_products(self, entry, info, folder, progress):
        number, source = entry["number"], entry["path"]
        known = self._evidence
        products = read_json(folder / "status.json", {}).get("products", {})
        first = info["groups"][0] if info["groups"] else None
        if first and first["eligible"]:
            slug = first["slug"]
            self._action(f"first_export:{number}", "investigate_export",
                         f"Analizar el PRIMER producto del archivo {number}, reutilizando evidencia confirmada",
                         input=source, slug=slug)
            self._action(f"refresh_first:{number}", "investigate_export",
                         f"Revalidar en la web el PRIMER producto del archivo {number}",
                         input=source, slug=slug, refresh=True)
            self._action(f"retry_first:{number}", "investigate_export",
                         f"Reintentar explícitamente revisiones del PRIMER producto del archivo {number}",
                         input=source, slug=slug, retry=True)
        awaiting = read_json(folder / AWAITING, {})
        waiting = [g for g in info["groups"] if g["eligible"] and len(g["references"]) <= MAX_REFERENCES
                   and products.get(g["slug"], {}).get("Status") not in {"validated", "rejected", "researched", "no_variants", "not_found"}]
        for key, label, tried, details in (
            ("investigate_export", "Investigar el siguiente producto/familia pendiente del archivo {} "
             "(un producto por paso)", {**progress, **awaiting}, {}),
            ("investigate_local", "Investigar sin IA el siguiente producto pendiente del archivo {}; no usa cuota",
             {**progress, **awaiting}, {"local": True}),
        ):
            group = next((g for g in waiting if any(
                (g["brand"].casefold(), ref) not in known and str(index) not in tried
                for ref, index in zip(g["references"], child_indexes(g), strict=True))), None)
            if group:
                self._action(f"{key}:{number}", "investigate_export", label.format(number),
                             input=source, slug=group["slug"], **details)
        failed = next((g for g in waiting if any(
            access_failed(awaiting.get(str(index), {}))
            for index in child_indexes(g))), None)
        if failed:
            self._action(f"retry_access:{number}", "investigate_export",
                         f"Revalidar acceso fallido del producto {failed['slug']} del archivo {number}; omite caché",
                         input=source, slug=failed["slug"], refresh=True)
