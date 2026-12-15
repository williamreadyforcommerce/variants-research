"""Investigación sin IA: confirma solo lo que la propia ficha oficial demuestra."""
from ..review import decision

NO_VARIANTS = "no_variants"  # ficha oficial con la referencia exacta y sin opciones
NOT_FOUND = "not_found"  # el buscador oficial no identifica la referencia


class Unresolved(ValueError):
    """La web oficial respondió y explica por qué no hay variantes demostradas."""

    def __init__(self, reason, outcome, page):
        super().__init__(reason)
        self.outcome, self.page = outcome, page


class NeedsAI(Exception):
    """La evidencia local no basta; el producto sigue pendiente para Codex."""

    def __init__(self, reason, outcome="", page=""):
        super().__init__(reason)
        self.outcome, self.page = outcome, page


class LocalReviewer:
    """Sustituye a Codex cuando la ficha vincula cada referencia con sus opciones.

    Las fichas separadas por modelo exigen interpretar si sus diferencias son variantes,
    así que nunca se confirman aquí. `validate` aplica después las mismas reglas.
    """

    version = "local-1"

    def __call__(self, context):
        variants = [fact for fact in context["facts"] if fact["kind"] == "variant"]
        if not variants or any(fact["method"] != "direct" for fact in variants):
            raise NeedsAI("Las fichas separadas por modelo requieren interpretación")
        return decision("confirmed", "Revisión local sin IA: el selector oficial vincula cada referencia "
                        "con su combinación de opciones.", [fact["id"] for fact in variants])
