"""Propuesta completa en CSV y Excel, verificada antes de sustituir la anterior."""
from collections import Counter
from pathlib import Path

from ..storage import atomic_json, read_json
from . import combine
from .actions import plan_actions
from .assistance import collect
from .delivery import prepare_deliveries
from .grouping import decisions, pending_groups, questions, single_reports
from .information import annotate_sources
from .options import apply_names, name_changes, pending_names
from .outcomes import apply_outcomes
from .sheets import publish, stage
from .status import apply_review
from .tables import proposal_table
from .titles import apply as apply_titles
from .titles import questions as pending_titles

NOTICE = ("Plan de acciones de prueba. Action vacía indica investigación pendiente. "
          "No se modificó el archivo original.")


def reconcile(frame, info, folder, reports, *, target_slug=None, target_slugs=None):
    """Reconstruye la propuesta con todo lo analizado hasta ahora, no solo con la selección actual."""
    if target_slug is not None and target_slugs is not None:
        raise ValueError("Seleccione un producto o una muestra, no ambos")
    selection = [target_slug] if target_slug is not None else target_slugs
    previous = read_json(folder / "plan.json", {}).get("explored_slugs", [])
    explored = list(dict.fromkeys([*previous, *(selection or [])]))
    collect(frame, info, folder, reports, folder.parents[2])
    original, reports = reports, combine.apply(reports, folder)
    asked = questions(frame.to_dict("records"), info, folder, reports)
    decided = decisions(asked, folder)
    output, changes, operations = plan_actions(frame, info,
                                               [*apply_names(reports, folder), *single_reports(asked, decided)],
                                               target_slugs=explored if selection else selection, prefer=explored)
    apply_outcomes(output, changes, operations, info, folder, decided)
    apply_titles(output, changes, folder, reports)
    annotate_sources(output, frame.to_dict("records"), info, folder, reports)
    output, changes, operations, ledger, cases = apply_review(frame, info, output, changes, operations, folder)
    for number, change in enumerate(changes, 2):
        change["output_row"] = number
    table = proposal_table(output, frame.columns)
    staged, sheet = stage(table, changes, info, folder, "catalogo_propuesto")
    pending = pending_names(info, folder, reports, ledger["products"])
    blocked = {group["slug"] for report in reports if report["key"] in pending for group in info["groups"]
               if group["brand"].casefold() == report["brand"].casefold()
               and set(group["references"]) & report["variants"].keys()}
    title_questions = pending_titles(info, folder, reports, rows=output)
    blocked.update(title_questions)
    deliveries, delivery_summary = prepare_deliveries(table, changes, info, ledger, cases, folder, blocked=blocked)
    requested = next((op for op in operations if op["slug"] == target_slug), None)
    scope_results = [op for op in operations if target_slugs is not None and op["slug"] in target_slugs]
    incomplete = ((requested and requested["status"] == "review")
                  or any(not op["fully_researched"] for op in scope_results))
    summary = {"source_sha256": info["sha256"], "source_rows": len(frame), "output_rows": len(table),
               "source_products": info["products"], "proposed": sum(op["status"] == "proposed" for op in operations),
               "review": sum(not op["fully_researched"] for op in operations),
               "status": "needs_review" if incomplete else "completed",
               "requested_slug": target_slug, "requested_result": requested, "csv": sheet["path"], "xlsx": sheet["xlsx"],
               "explored_slugs": explored, "requested_slugs": target_slugs, "scope_results": scope_results,
               "action_counts": dict(Counter(table["Action"])), "import_ready": False,
               "status_counts": ledger["counts"], "status_file": str(folder / "status.json"),
               "option_names": {"pending": len(pending_names(info, folder, reports, ledger["products"])),
                                "changed": name_changes(folder, reports)},
               "option_merges": {"pending": len(combine.pending(folder, original, info)),
                                 "changed": combine.changes(folder, original)},
               "grouping": {"pending": len(pending_groups(asked, folder, ledger["products"]))},
               "provisional_slugs": True, "notice": NOTICE, "operations": operations,
               "csv_sha256": sheet["sha256"], "xlsx_sha256": sheet["xlsx_sha256"]}
    summary["deliveries"] = delivery_summary
    summary["title_reviews"] = {"pending": len(title_questions)}
    # Preparar ambos formatos antes de sustituir cualquier resultado anterior.
    publish([*staged, *deliveries])
    for name, data in (("cambios", changes), ("plan", summary), ("status", ledger), ("cases", cases)):
        atomic_json(folder / f"{name}.json", data)
    return summary


def save_metrics(result, run):
    """Añade la medición ya cerrada de la corrida al plan guardado."""
    result["metrics"] = {"path": str(run.path), **run.data}
    atomic_json(Path(result["status_file"]).parent / "plan.json", result)
    return result
