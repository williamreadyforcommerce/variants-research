"""Resultado de los productos sin variantes demostradas, con una explicación para el archivo."""
from ..research.local import NO_VARIANTS, NOT_FOUND
from ..storage import read_json
from .actions import MISSING_EVIDENCE
from .inventory import child_indexes
from .tables import SETTLED_ACTIONS

AWAITING = "pendientes_ia.json"  # referencias que la revisión local no pudo demostrar
SEPARATE = "separate_pages"
# Resultado -> Status que le corresponde.
STATUSES = {NO_VARIANTS: "no_variants", NOT_FOUND: "not_found", SEPARATE: "needs_review"}
NOT_RESEARCHED = "Aún no investigado"
SEPARATE_TEXT = ("Cada variante tiene su propia ficha oficial, sin un selector que las una. "
                 "Falta interpretar si esas fichas separadas son del mismo producto.")

# Motivo técnico -> (explicación, si Codex puede resolverlo).
REASONS = {
    "no publica opciones": (
        "Ficha oficial encontrada, sin opciones para elegir. No confirma que sea un producto único.", False),
    "Sin resultados en el buscador oficial": (
        "No encontrado en la web oficial: su buscador no devuelve nada para la referencia. "
        "Puede estar descontinuado o publicado con otra referencia.", False),
    "Varios resultados en el buscador oficial": (
        "No encontrado con certeza en la web oficial: su buscador devuelve varios productos "
        "y ninguno queda identificado con la referencia.", False),
    "Sin combinaciones estructuradas verificables": (
        "La página oficial encontrada no identifica la referencia o muestra opciones que el programa "
        "todavía no sabe leer.", False),
    "Falta un nombre o valor individual de opción": (
        "Su ficha sí tiene variantes, pero alguna opción trae un valor compuesto (como A/B) "
        "que las reglas actuales no aceptan.", False),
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


def apply_outcomes(output, lineage, operations, info, folder):
    """Anota cada producto sin evidencia de variantes. Solo una ficha sin opciones acredita No Change."""
    journal, awaiting = read_json(folder / "progreso.json", {}), read_json(folder / AWAITING, {})
    groups = {group["slug"]: group for group in info["groups"]}
    originals = {origin["source_index"]: row for row, origin in zip(output, lineage, strict=True)
                 if origin.get("source_index") is not None}
    for op in operations:
        if op["status"] != "review" or op["reason"] != MISSING_EVIDENCE:
            continue
        group = groups[op["slug"]]
        attempts = [attempt for key in map(str, child_indexes(group))
                    if (attempt := journal.get(key) or awaiting.get(key))]
        if not attempts:
            continue
        outcome = _outcome(attempts, len(child_indexes(group)))
        pages = sorted({attempt["page"] for attempt in attempts if attempt.get("page")})
        texts = ([SEPARATE_TEXT] if outcome == SEPARATE else
                 dict.fromkeys(explain(attempt.get("reason", ""))[0] for attempt in attempts))
        op.update(outcome=outcome, detail=" ".join([*texts, *pages]))
        rows = [originals[index] for index in group["indexes"]]
        if outcome == NO_VARIANTS and all(row["Action"] in SETTLED_ACTIONS for row in rows):
            del op["reason"]
            op.update(status="proposed", kind="no_change", fully_researched=True,
                      evidence=sorted({attempt["report"] for attempt in attempts if attempt.get("report")}))
            for row in rows:
                row["Action"] = "No Change"


def _outcome(attempts, references):
    outcomes = {attempt.get("outcome", "") for attempt in attempts}
    if len(attempts) < references or len(outcomes) != 1:
        return ""
    outcome = outcomes.pop()
    return SEPARATE if outcome == NO_VARIANTS and references > 1 else outcome


def case_detail(case):
    """Texto de Status Detail para todas las filas del caso."""
    if case["Status"] in {"validated", "rejected"}:
        decision = "Aprobado en tu revisión." if case["Status"] == "validated" else "Rechazado en tu revisión."
        return " ".join(filter(None, [decision, case["detail"]]))
    if case["detail"]:
        return case["detail"]
    if case["can_validate"]:
        return "Evidencia completa en la web oficial; falta tu revisión."
    return explain(case["reason"])[0]
