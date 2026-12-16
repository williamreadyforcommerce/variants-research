"""Resultado de los productos sin variantes demostradas, con una explicación para el archivo."""
from datetime import UTC, datetime, timedelta

from ..research.local import NO_VARIANTS, NOT_FOUND
from ..storage import read_json
from .actions import MISSING_EVIDENCE
from .inventory import child_indexes
from .tables import SETTLED_ACTIONS

AWAITING = "pendientes_ia.json"  # referencias que la revisión local no pudo demostrar
ACCESS_ERROR = "Visita detenida en "
SEPARATE = "separate_pages"  # variantes del archivo sin opciones en la web: decide la IA
GROUPED = "grouping_reviewed"
# Resultado -> Status que le corresponde.
STATUSES = {NO_VARIANTS: "no_variants", NOT_FOUND: "not_found", SEPARATE: "needs_review"}
NOT_RESEARCHED = "Aún no investigado"
SEPARATE_TEXT = ("Sus variantes están en fichas separadas y sin opciones: la web no confirma que formen un grupo. "
                 "Falta que la IA revise si están bien agrupadas o deben pasar a single.")

# Motivo técnico -> (explicación, si Codex puede resolverlo).
REASONS = {
    "No encontrado por part number o barcode": (
        "No encontrado por part number o barcode en la web oficial. "
        "Se conserva sin cambios, pendiente de otra validación futura.", False),
    "no publica opciones": (
        "Ficha oficial encontrada, sin opciones para elegir. No confirma que sea un producto único.", False),
    "Sin resultados en el buscador oficial": (
        "No encontrado en la web oficial: su buscador no devuelve nada para la referencia. "
        "Se conserva sin cambios, pendiente de otra validación futura.", False),
    "Varios resultados en el buscador oficial": (
        "No encontrado con certeza en la web oficial: su buscador devuelve varios productos "
        "y ninguno queda identificado con la referencia. Pendiente de otra validación futura.", False),
    "Sin combinaciones estructuradas verificables": (
        "La página oficial encontrada no identifica la referencia o muestra opciones que el programa "
        "todavía no sabe leer.", False),
    "Falta un nombre o valor individual de opción": (
        "Su ficha sí tiene variantes, pero alguna opción trae un valor compuesto (como A/B) "
        "que las reglas actuales no aceptan.", False),
    "Configuración incompleta o identidad contradictoria": (
        "Su ficha oficial agrupa variantes de una forma que las reglas actuales no aceptan, "
        "por ejemplo con más de tres opciones.", False),
    "La IA debe unirlas en": (
        "Su familia oficial tiene 4 opciones o más. La IA debe unirlas en 3, sin perder valores ni variantes.", True),
    "Una sola referencia no prueba una configuración única": (
        "La web solo muestra esta referencia y no dice si existen otras variantes.", False),
    "Las fichas separadas por modelo requieren interpretación": (
        "Las variantes están en páginas separadas y hay que interpretar si son del mismo producto.", True),
    "Codex debe localizar primero el sitio oficial de la marca": (
        "Todavía no se ha localizado la web oficial de la marca.", True),
    MISSING_EVIDENCE: (NOT_RESEARCHED, False),
}


def explain(reason):
    """Explicación llana y si Codex ayudaría; un motivo desconocido se muestra tal cual."""
    return next((text for technical, text in REASONS.items() if technical in reason),
                (reason or "Sin motivo registrado.", False))


def load_attempts(folder):
    """Último resultado conocido de cada fila; un intento completo prevalece sobre una espera."""
    return {**read_json(folder / AWAITING, {}), **read_json(folder / "progreso.json", {})}


# Motivos que dependían de reglas anteriores: al cambiar las reglas se vuelve a intentar.
REOPENED = ("el catálogo admite 3", "Configuración incompleta o identidad contradictoria",
            "Falta un nombre o valor individual de opción")


def access_failed(attempt):
    """El sitio no respondió: no dice nada sobre el producto."""
    return ACCESS_ERROR in attempt.get("reason", "")


def unfinished(attempt):
    """Intento sin respuesta: fallo de acceso o corrida interrumpida."""
    return attempt.get("status") in {"started", "interrupted"} or access_failed(attempt)


def retryable(attempt):
    """Un bloqueo se respeta un día; los fallos temporales pueden reintentarse en la siguiente corrida."""
    if not access_failed(attempt) or "(temporary)" in attempt["reason"]:
        return unfinished(attempt)
    tried = attempt.get("attempted_at")
    return bool(tried) and datetime.now(UTC) - datetime.fromisoformat(tried) > timedelta(days=1)


def needs_decision(outcome, status, actions):
    """La IA puede confirmar un grupo sin más; separarlo cambia el catálogo y lo decide el responsable."""
    return outcome == GROUPED and status != "validated" and set(actions) != {"No Change"}


def attempts_by_row(group, journal):
    return {index: journal[str(index)] for index in child_indexes(group) if str(index) in journal}


def group_outcome(group, attempts):
    """Resultado del producto, o vacío si falta investigar o hubo otro problema."""
    outcomes = {attempt.get("outcome", "") for attempt in attempts.values()}
    if len(attempts) < len(child_indexes(group)) or not outcomes or not outcomes <= {NO_VARIANTS, NOT_FOUND}:
        return ""
    if NO_VARIANTS not in outcomes:
        return NOT_FOUND
    return NO_VARIANTS if group["kind"] == "single" else SEPARATE


def apply_outcomes(output, lineage, operations, info, folder, decided):
    """Anota cada producto sin evidencia de variantes y aplica la revisión de su agrupación."""
    journal = load_attempts(folder)
    groups = {group["slug"]: group for group in info["groups"]}
    originals = {origin["source_index"]: row for row, origin in zip(output, lineage, strict=True)
                 if origin.get("source_index") is not None}
    for op in operations:
        group, decision = groups[op["slug"]], decided.get(op["slug"])
        attempts = attempts_by_row(group, journal)
        rows = [originals[index] for index in group["indexes"]]
        if decision and decision["singles"]:
            _apply_split(op, rows, attempts, decision)
        elif attempts and op["status"] == "review" and op["reason"] == MISSING_EVIDENCE:
            _apply_unchanged(op, rows, attempts, decision, group_outcome(group, attempts))


def _apply_split(op, rows, attempts, decision):
    moved = [row for row in rows if row["Part Numbers"] in decision["singles"]]
    if op["status"] != "proposed" or any(row["Action"] != "Delete" for row in moved):
        op["fully_researched"] = False  # El planificador rechazó algún traslado; su motivo ya consta.
        return
    op.pop("reason", None)
    refs = ", ".join(decision["singles"])
    op.update(kind="split", outcome=GROUPED, fully_researched=True, evidence=_reports(attempts),
              detail=_detail([f"Revisado por la IA: no corresponden a este grupo y pasan a single: {refs}.",
                              decision["reason"]], rows, attempts))
    for row in rows:
        row["Action"] = row["Action"] or "No Change"


def _apply_unchanged(op, rows, attempts, decision, outcome):
    texts = list(dict.fromkeys(explain(attempt.get("reason", ""))[0] for attempt in attempts.values()))
    proven = outcome == NO_VARIANTS
    if outcome == SEPARATE:
        proven = bool(decision) and decision["result"] == "variant"
        texts = (["Revisado por la IA: las variantes están bien agrupadas.", decision["reason"]] if proven else
                 ["La IA no pudo confirmar si el grupo es correcto; hace falta tu criterio.", decision["reason"]]
                 if decision else [SEPARATE_TEXT])
        outcome = GROUPED if proven else SEPARATE
    op.update(outcome=outcome, detail=_detail(texts, rows, attempts))
    if not (proven or outcome == NOT_FOUND) or any(row["Action"] not in SETTLED_ACTIONS for row in rows):
        return
    for row in rows:
        row["Action"] = "No Change"
    op["kind"] = "no_change"
    if proven:  # Un producto no encontrado se conserva, pero no hay ficha que lo acredite.
        del op["reason"]
        op.update(status="proposed", fully_researched=True, evidence=_reports(attempts))


def _reports(attempts):
    return sorted({attempt["report"] for attempt in attempts.values() if attempt.get("report")})


def _detail(texts, rows, attempts):
    """Explicación, referencias que la web no publica y enlaces consultados."""
    outcomes = {attempt.get("outcome") for attempt in attempts.values()}
    if outcomes == {NO_VARIANTS, NOT_FOUND}:
        missing = [row["Part Numbers"] for row, attempt in zip(rows[-len(attempts):], attempts.values(), strict=True)
                   if attempt["outcome"] == NOT_FOUND]
        texts = [*texts, "No encontradas en la web oficial: " + ", ".join(missing) + "."]
    pages = sorted({attempt["page"] for attempt in attempts.values() if attempt.get("page")})
    return " ".join(filter(None, [*texts, *pages]))


def case_detail(case):
    """Texto de Status Detail para todas las filas del caso."""
    if case["Status"] in {"validated", "rejected"}:
        decision = "Aprobado en tu revisión." if case["Status"] == "validated" else "Rechazado en tu revisión."
        return " ".join(filter(None, [decision, case["detail"]]))
    if case["detail"]:
        return case["detail"]
    if case["can_validate"]:
        return "Evidencia completa en la web oficial."
    return explain(case["reason"])[0]
