"""Inventario y reconstrucción conservadora de exports mixtos, siempre en runs/."""
import csv
import hashlib
import json
import logging
import shutil
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd

from catalog import digest
from families import COLUMNS, IDS, OPTIONS, field_roles, pairs, read_table
from policy import literal, load_rules, normalize
from review import validate

VERSION = "mixed-export-actions-2"


def save_json(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def inventory(frame):
    records = frame.to_dict("records")
    groups = {}
    for i, row in enumerate(records):
        key = row["Slug"] or f"@row:{i + 2}"
        groups.setdefault(key, []).append(i)
    result, refs, skus = [], defaultdict(set), defaultdict(list)
    for slug, indexes in groups.items():
        rows = [records[i] for i in indexes]
        first = rows[0]
        brands = {normalize(r["Brands"]): r["Brands"] for r in rows if r["Brands"]}
        brand = next(iter(brands.values())) if len(brands) == 1 else ""
        kind = "single" if len(rows) == 1 else "parent"
        issues, structural = [], []
        if not literal(first["Slug"]):
            issues.append("Slug ausente o inválido; no se infiere por proximidad")
        if not brand or not first["Brands"]:
            issues.append("Marca del producto ausente o contradictoria")
        if not first["Title"].strip():
            issues.append("Producto sin título")
        children = rows if kind == "single" else rows[1:]
        if kind == "single" and any(first[k] for k in OPTIONS):
            issues.append("Fila aislada con opciones; verificar si es una variante huérfana")
        if kind == "parent" and (any(first[k] for k in IDS) or any(first[k] for k in OPTIONS)):
            issues.append("Primera fila con identificadores u opciones; parent sin delimitar")
        part_numbers = [r["Part Numbers"] for r in children]
        if any(not literal(ref) for ref in part_numbers):
            issues.append("Referencia ausente o inválida")
        if len(set(part_numbers)) != len(part_numbers):
            issues.append("Referencia repetida en el producto")
        if kind == "parent":
            combinations, names = set(), None
            for row in children:
                try:
                    options = pairs(row)
                    fields = tuple(normalize(k) for k, _ in options)
                    combination = tuple((normalize(k), normalize(v)) for k, v in options)
                    if not options or (names is not None and names != fields) or combination in combinations:
                        structural.append("Opciones existentes incompletas, repetidas o incompatibles")
                    names = fields if names is None else names
                    combinations.add(combination)
                except ValueError:
                    structural.append("Opciones existentes incompletas o discontinuas")
                if row["Brands"]:
                    structural.append("Marca en una hija; se conservará y quedará registrada")
        for row in children:
            if row["Part Numbers"] and brand:
                refs[(normalize(brand), row["Part Numbers"])].add(slug)
            if row["SKU"]:
                skus[row["SKU"]].append(slug)
        result.append({"slug": slug, "brand": brand, "kind": kind, "indexes": indexes,
                       "title": first["Title"],
                       "source_rows": [i + 2 for i in indexes], "references": part_numbers,
                       "issues": issues, "structural_notes": sorted(set(structural))})
    for group in result:
        if any(len(refs[(normalize(group["brand"]), ref)]) > 1 for ref in group["references"]):
            group["issues"].append("Referencia repetida en distintos productos de la misma marca")
        if any(len(skus[records[i]["SKU"]]) > 1 for i in group["indexes"] if records[i]["SKU"]):
            group["issues"].append("SKU repetido en distintos productos")
        group["eligible"] = not group["issues"]
    counts = Counter(g["kind"] for g in result)
    return {"rows": len(frame), "products": len(result), "singles": counts["single"],
            "parents": counts["parent"], "children": sum(len(g["indexes"]) - 1 for g in result if g["kind"] == "parent"),
            "eligible": sum(g["eligible"] for g in result),
            "blocked": sum(not g["eligible"] for g in result),
            "brands": dict(Counter(g["brand"] or "sin resolver" for g in result)),
            "optimization": "Export declarado sin optimizar ni investigar; el seguimiento pertenece exclusivamente al Status del programa",
            "groups": result}


def inspect_local(path, root, mapping=None):
    path, root = Path(path).resolve(), Path(root).resolve()
    roles = field_roles(mapping)
    frame = read_table(path, numeric=roles)
    fingerprint = hashlib.sha256(path.read_bytes()).hexdigest()
    # Cambios en código/reglas/mapa crean otra propuesta, no reutilizan resultados antiguos.
    modules = ["export_workflow.py", "mixed_pilot.py", "audit.py", "telemetry.py", "actions.py", "families.py", "catalog.py", "trial.py", "review.py", "policy.py",
               "sources.py", "browser.py", "indexed.py", "discovery.py"]
    scope = digest([fingerprint, path.suffix.lower(), load_rules(), roles, VERSION,
                    [(name, Path(__file__).with_name(name).read_text(encoding="utf-8")) for name in modules]])[:16]
    folder = root / ("export-" + scope)
    info = inventory(frame)
    info.update(source=str(path), sha256=fingerprint, columns=list(frame.columns), version=VERSION,
                format=path.suffix.lower(), inspected_at=datetime.now(timezone.utc).isoformat(),
                source_modified_at=datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
                rules=load_rules(), field_roles=roles, snapshot=str(folder / "fuente.json"))
    ledger = folder / "status.json"
    info["status_counts"] = {"pending": info["products"]}
    if ledger.exists():
        data = json.loads(ledger.read_text(encoding="utf-8"))
        if data.get("authority") == "script" and data.get("source_sha256") == fingerprint:
            info["status_counts"] = dict(Counter(p["Status"] for p in data["products"].values()))
    return frame, info, folder


def prepare(path, root, mapping=None):
    frame, info, folder = inspect_local(path, root, mapping)
    path = Path(path)
    folder.mkdir(parents=True, exist_ok=True)
    original = folder / ("original" + path.suffix.lower())
    if not original.exists():
        shutil.copyfile(path, original)
    if hashlib.sha256(original.read_bytes()).hexdigest() != info["sha256"]:
        raise ValueError("La copia de origen no coincide con la huella del export.")
    save_json(folder / "fuente.json", {"sha256": info["sha256"], "columns": list(frame.columns),
                                     "records": frame.to_dict("records")})
    save_json(folder / "inventario.json", info)
    from audit import initial_status
    initial_status(info, folder)
    return frame, info, folder


def evidence_reports(root):
    """El último informe por marca/referencia sustituye al anterior, incluso en revisión."""
    latest = {}
    paths = sorted(Path(root).rglob("informe.json"), key=lambda p: (p.stat().st_mtime_ns, str(p)))
    for path in paths:
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
            evidence = report.get("evidence", {})
            product = report.get("product", {})
            brand, part = evidence.get("brand") or product.get("Brands"), evidence.get("part") or product.get("Part Numbers")
            if brand and part:
                latest[(normalize(brand), part)] = (path, report)
        except (ValueError, OSError, AttributeError, TypeError):
            continue
    accepted = []
    for path, report in latest.values():
        try:
            evidence = report["evidence"]
            status, _, variants = validate(evidence, report["decision"])
            if status not in {"confirmed", "single"} or report.get("status") != status:
                continue
            if status == "single":
                part = evidence.get("part") or report.get("product", {}).get("Part Numbers")
                if not literal(part):
                    continue
                accepted.append({"brand": evidence["brand"], "key": digest([normalize(evidence["brand"]), "single", part]),
                                 "model": evidence["model"], "variants": {part: []}, "kind": "single", "report": str(path)})
                continue
            families = {f["family"] for f in evidence["facts"] if f.get("family")}
            identity = ["family", next(iter(families))] if len(families) == 1 else ["model", evidence["model"]]
            hosts = sorted({urlsplit(s["url"]).netloc for s in evidence.get("sources", []) if s.get("url")})
            accepted.append({"brand": evidence["brand"], "key": digest([normalize(evidence["brand"]), hosts, identity]),
                             "model": evidence["model"], "variants": dict(variants), "report": str(path)})
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            continue
    return accepted


def write_excel(table, lineage, info, target):
    """Copia Excel con identificadores literales y estilos de sus filas de origen."""
    from copy import copy
    from openpyxl import Workbook, load_workbook
    book = Workbook()
    sheet = book.active
    sheet.title = "Propuesta"
    sheet.append(list(table.columns))
    source_book = None
    try:
        if Path(info["source"]).suffix.lower() == ".xlsx":
            source_book = load_workbook(info["source"])
            original = source_book.active
            for column, cell in enumerate(original[1], 1):
                sheet.cell(1, column)._style = copy(cell._style)
            for column, dimension in original.column_dimensions.items():
                sheet.column_dimensions[column].width = dimension.width
        for number, (record, origin) in enumerate(zip(table.to_dict("records"), lineage), 2):
            source_index = origin.get("source_index")
            if source_index is None:
                source_index = origin.get("copied_from_index", origin.get("template_index"))
            for column, key in enumerate(table.columns, 1):
                cell = sheet.cell(number, column, record[key])
                cell.data_type = "s"
                if key in IDS:
                    cell.number_format = "@"
                if source_book is not None and source_index is not None:
                    cell._style = copy(original.cell(source_index + 2, column)._style)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        book.save(target)
    finally:
        if source_book is not None:
            source_book.close()
        book.close()


def reconcile(frame, info, folder, reports, *, target_slug=None, target_slugs=None):
    from actions import plan_actions
    output, changes, operations = plan_actions(frame, info, reports, target_slug=target_slug, target_slugs=target_slugs)
    from audit import apply_review
    output, changes, operations, ledger, cases = apply_review(frame, info, output, changes, operations, reports, folder)
    for number, change in enumerate(changes, 2):
        change["output_row"] = number
    columns = [*frame.columns, *([] if "Status" in frame.columns else ["Status"])]
    table = pd.DataFrame(output, columns=columns, dtype=str)
    target = folder / "catalogo_propuesto.csv"
    temporary = target.with_suffix(".csv.tmp")
    excel = folder / "catalogo_propuesto.xlsx"
    excel_temp = folder / "catalogo_propuesto.tmp.xlsx"
    table.to_csv(temporary, index=False, encoding="utf-8-sig", quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    restored = pd.read_csv(temporary, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if not restored.equals(table):
        raise ValueError("El CSV no conserva los valores al volver a leerlo")
    write_excel(table, changes, info, excel_temp)
    if not read_table(excel_temp).equals(table):
        raise ValueError("La copia Excel no conserva los valores al volver a leerla")
    selected = next((op for op in operations if op["slug"] == target_slug), None)
    status = "needs_review" if selected and selected["status"] == "review" else "completed"
    scope_results = [op for op in operations if target_slugs is not None and op["slug"] in target_slugs]
    if scope_results and any(not op["fully_researched"] for op in scope_results):
        status = "needs_review"
    summary = {"source_sha256": info["sha256"], "source_rows": len(frame), "output_rows": len(table),
               "source_products": info["products"], "proposed": sum(op["status"] == "proposed" for op in operations),
               "review": sum(not op["fully_researched"] for op in operations), "status": status,
               "requested_slug": target_slug, "requested_result": selected, "csv": str(target), "xlsx": str(excel),
               "requested_slugs": target_slugs, "scope_results": scope_results,
               "action_counts": dict(Counter(table["Action"])), "import_ready": False,
               "status_counts": ledger["counts"], "status_file": str(folder / "status.json"),
               "provisional_slugs": True, "notice": "Plan de acciones de prueba. Action vacía indica investigación pendiente. No se modificó el archivo original.",
               "operations": operations, "csv_sha256": hashlib.sha256(temporary.read_bytes()).hexdigest(),
               "xlsx_sha256": hashlib.sha256(excel_temp.read_bytes()).hexdigest()}
    # Preparar ambos formatos antes de sustituir cualquier resultado anterior.
    excel_temp.replace(excel)
    temporary.replace(target)
    save_json(folder / "cambios.json", changes)
    save_json(folder / "plan.json", summary)
    save_json(folder / "status.json", ledger)
    save_json(folder / "cases.json", cases)
    return summary


def _workflow(path, root, *, slug=None, product_number=None, investigate=False, mapping=None, engine=None,
             retry=False, refresh=False):
    frame, info, folder = prepare(path, root, mapping)
    if product_number is not None:
        if slug is not None or not 1 <= product_number <= len(info["groups"]):
            raise ValueError("Seleccione un número de producto del inventario")
        slug = info["groups"][product_number - 1]["slug"]
    reports = evidence_reports(root)
    if investigate:
        group = next((g for g in info["groups"] if g["slug"] == slug), None)
        if group is None or not group["eligible"]:
            raise ValueError("Seleccione un Slug elegible del inventario antes de investigar")
        if len(group["references"]) > 20:
            raise ValueError("El ensayo por producto admite hasta 20 referencias existentes; revisar este alcance")
        from telemetry import count
        from audit import mark_researching
        ledger = json.loads((folder / "status.json").read_text(encoding="utf-8"))
        if ledger["products"][slug]["Status"] in {"validated", "rejected"} and not retry and not refresh:
            count("products_resumed")
            return reconcile(frame, info, folder, reports, target_slug=slug)
        from trial import trial
        from review import Codex
        journal_path = folder / "progreso.json"
        journal = json.loads(journal_path.read_text(encoding="utf-8")) if journal_path.exists() else {}
        records = frame.to_dict("records")
        child_indexes = group["indexes"] if group["kind"] == "single" else group["indexes"][1:]
        for index in child_indexes:
            row = records[index]
            key = str(index)
            known = {ref for r in reports if normalize(r["brand"]) == normalize(group["brand"])
                     for ref in r["variants"]}
            if row["Part Numbers"] in known and not refresh:
                count("references_reused")
                continue
            if key in journal and not retry and not refresh:
                count("references_not_repeated")
                logging.info("Referencia ya intentada; estado %s. No se repite automáticamente.", journal[key]["status"])
                continue
            engine = engine or Codex()
            logging.info("Investigar referencia %s del producto %s", row["Part Numbers"], group["slug"])
            # El SKU no se usa para buscar: solo es la clave local del ensayo.
            item = {"Brands": group["brand"], "Part Numbers": row["Part Numbers"],
                    "SKU": row["SKU"] or "local-" + digest([info["sha256"], index])[:12],
                    "Title": records[group["indexes"][0]]["Title"]}
            journal[key] = {"slug": group["slug"], "source_row": index + 2, "status": "started"}
            save_json(journal_path, journal)
            mark_researching(folder, slug)
            try:
                report = trial(None, group["brand"], folder / "evidence", engine, item=item, export=False, refresh=refresh)
            except BaseException as error:
                journal[key].update(status="interrupted", reason=type(error).__name__)
                save_json(journal_path, journal)
                mark_researching(folder, slug, status="needs_review", reason="Intento interrumpido: " + type(error).__name__)
                try:
                    reconcile(frame, info, folder, evidence_reports(root), target_slug=slug)
                except (OSError, ValueError):
                    logging.warning("No se pudo regenerar la copia; el intento interrumpido permanece registrado.")
                raise
            journal[key].update(status=report["status"], reason=report.get("reason") or report.get("error", ""),
                                report=str(folder / "evidence" / digest(item)[:16] / "informe.json"))
            save_json(journal_path, journal)
            reports = evidence_reports(root)
            # Guardar la propuesta después de cada referencia para poder reanudar.
            reconcile(frame, info, folder, reports, target_slug=slug)
    return reconcile(frame, info, folder, reports, target_slug=slug)


def workflow(path, root, **kwargs):
    from telemetry import Run
    with Run(root, "investigate_product" if kwargs.get("investigate") else "reconstruct",
             file=Path(path).name, slug=kwargs.get("slug"), product_number=kwargs.get("product_number")) as run:
        result = _workflow(path, root, **kwargs)
        run.data["result"] = result["status"]
        run.data["source_sha256"] = result["source_sha256"]
    result["metrics"] = {"path": str(run.path), **run.data}
    save_json(Path(result["csv"]).parent / "plan.json", result)
    return result
