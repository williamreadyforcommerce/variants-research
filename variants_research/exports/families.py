"""CSV de prueba de una familia confirmada, con el mismo contrato Action del export mixto."""
import hashlib
from pathlib import Path

from ..catalog import digest
from ..review import validate
from ..storage import atomic_json
from .actions import plan_actions
from .information import annotate_sources
from .inventory import inventory
from .status import apply_review
from .tables import (
    field_roles,
    proposal_table,
    read_table,
    unclassified_columns,
    write_verified_csv,
)


def read_export(path, roles):
    frame = read_table(path, numeric=roles)
    if unclassified_columns(frame.columns, roles):
        raise ValueError("Clasifique las columnas adicionales con --fields antes de convertir.")
    return frame


def apply_evidence(frame, roles, evidence, variants, report):
    """Plan para todo el archivo usando un único informe ya validado."""
    info = {**inventory(frame), "field_roles": roles}
    claims = [{"brand": evidence["brand"], "key": digest([evidence["brand"], evidence["model"]]),
               "model": evidence["model"], "variants": dict(variants), "report": report}]
    rows, lineage, operations = plan_actions(frame, info, claims)
    if not any(op["status"] == "proposed" for op in operations):
        raise ValueError("No se pudo preparar una familia con evidencia completa")
    return info, rows, lineage, operations


def export_family(path, report, target, mapping=None):
    roles = field_roles(mapping)
    frame = read_export(path, roles)
    temporary = target.with_suffix(".csv.tmp")
    if report.get("status") != "confirmed":
        write_verified_csv(frame.iloc[:0], temporary)
        temporary.replace(target)
        return 0
    evidence = report["evidence"]
    status, reason, variants = validate(evidence, report["decision"])
    if status != "confirmed":
        raise ValueError(reason)
    proof = target.with_suffix(".evidence.json")
    atomic_json(proof, report)
    info, rows, lineage, operations = apply_evidence(frame, roles, evidence, variants, str(proof.resolve()))
    annotate_sources(rows, frame.to_dict("records"), info, target.parent,
                     [{"brand": evidence["brand"], "report": str(proof.resolve())}])
    info["sha256"] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    rows, _, _, ledger, cases = apply_review(frame, info, rows, lineage, operations, target.parent)
    write_verified_csv(proposal_table(rows, frame.columns), temporary)
    temporary.replace(target)
    atomic_json(target.parent / "status.json", ledger)
    atomic_json(target.parent / "cases.json", cases)
    return len(rows)
