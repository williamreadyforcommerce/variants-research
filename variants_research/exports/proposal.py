"""Propuesta completa en CSV y Excel, verificada antes de sustituir la anterior."""
import hashlib
from collections import Counter
from copy import copy
from pathlib import Path

from openpyxl import Workbook, load_workbook

from ..storage import atomic_json
from .actions import plan_actions
from .options import apply_names, name_changes, pending_names
from .status import apply_review
from .tables import IDS, proposal_table, read_table, write_verified_csv

NOTICE = ("Plan de acciones de prueba. Action vacía indica investigación pendiente. "
          "No se modificó el archivo original.")


def reconcile(frame, info, folder, reports, *, target_slug=None, target_slugs=None):
    output, changes, operations = plan_actions(frame, info, apply_names(reports, folder), target_slug=target_slug, target_slugs=target_slugs)
    output, changes, operations, ledger, cases = apply_review(frame, info, output, changes, operations, folder)
    for number, change in enumerate(changes, 2):
        change["output_row"] = number
    table = proposal_table(output, frame.columns)
    target, excel = folder / "catalogo_propuesto.csv", folder / "catalogo_propuesto.xlsx"
    temporary, excel_temp = target.with_suffix(".csv.tmp"), folder / "catalogo_propuesto.tmp.xlsx"
    write_verified_csv(table, temporary)
    write_excel(table, changes, info, excel_temp)
    if not read_table(excel_temp).equals(table):
        raise ValueError("La copia Excel no conserva los valores al volver a leerla")
    requested = next((op for op in operations if op["slug"] == target_slug), None)
    scope_results = [op for op in operations if target_slugs is not None and op["slug"] in target_slugs]
    incomplete = ((requested and requested["status"] == "review")
                  or any(not op["fully_researched"] for op in scope_results))
    summary = {"source_sha256": info["sha256"], "source_rows": len(frame), "output_rows": len(table),
               "source_products": info["products"], "proposed": sum(op["status"] == "proposed" for op in operations),
               "review": sum(not op["fully_researched"] for op in operations),
               "status": "needs_review" if incomplete else "completed",
               "requested_slug": target_slug, "requested_result": requested, "csv": str(target), "xlsx": str(excel),
               "requested_slugs": target_slugs, "scope_results": scope_results,
               "action_counts": dict(Counter(table["Action"])), "import_ready": False,
               "status_counts": ledger["counts"], "status_file": str(folder / "status.json"),
               "option_names": {"pending": len(pending_names(info, folder, reports, ledger["products"])),
                                "changed": name_changes(folder, reports)},
               "provisional_slugs": True, "notice": NOTICE, "operations": operations,
               "csv_sha256": _sha256(temporary), "xlsx_sha256": _sha256(excel_temp)}
    # Preparar ambos formatos antes de sustituir cualquier resultado anterior.
    excel_temp.replace(excel)
    temporary.replace(target)
    for name, data in (("cambios", changes), ("plan", summary), ("status", ledger), ("cases", cases)):
        atomic_json(folder / f"{name}.json", data)
    return summary


def save_metrics(result, run):
    """Añade la medición ya cerrada de la corrida al plan guardado."""
    result["metrics"] = {"path": str(run.path), **run.data}
    atomic_json(Path(result["csv"]).parent / "plan.json", result)
    return result


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_excel(table, lineage, info, target):
    """Copia Excel con identificadores literales y estilos de sus filas de origen."""
    book = Workbook()
    sheet = book.active
    sheet.title = "Propuesta"
    sheet.append(list(table.columns))
    source_book = original = None
    try:
        if Path(info["source"]).suffix.lower() == ".xlsx":
            source_book = load_workbook(info["source"])
            original = source_book.active
            for column, cell in enumerate(original[1], 1):
                sheet.cell(1, column)._style = copy(cell._style)
            for column, dimension in original.column_dimensions.items():
                sheet.column_dimensions[column].width = dimension.width
        for number, (record, origin) in enumerate(zip(table.to_dict("records"), lineage, strict=True), 2):
            source_index = origin.get("source_index")
            if source_index is None:
                source_index = origin.get("copied_from_index", origin.get("template_index"))
            for column, key in enumerate(table.columns, 1):
                cell = sheet.cell(number, column, record[key])
                cell.data_type = "s"
                if key in IDS:
                    cell.number_format = "@"
                if original is not None and source_index is not None:
                    cell._style = copy(original.cell(source_index + 2, column)._style)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        book.save(target)
    finally:
        if source_book is not None:
            source_book.close()
        book.close()
