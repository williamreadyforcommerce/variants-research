"""Reglas persistentes y controles que ninguna respuesta de IA puede desactivar."""
import re
import unicodedata

from .catalog import MAX_OFFICIAL, MAX_OPTIONS
from .paths import RULES
from .storage import read_json


def load_rules(path=RULES):
    rules = read_json(path)
    if (not isinstance(rules, dict) or set(rules) != {"version", "min_options", "max_options", "instructions"}
            or not isinstance(rules["version"], str) or not rules["version"].strip()
            or type(rules["min_options"]) is not int or type(rules["max_options"]) is not int
            or rules["min_options"] != 1 or rules["max_options"] != MAX_OPTIONS
            or not isinstance(rules["instructions"], list) or not rules["instructions"]
            or not all(isinstance(s, str) and s.strip() for s in rules["instructions"])):
        raise ValueError("Reglas inválidas. El intervalo fijo de Apollo es de una a tres opciones.")
    return rules


def normalize(value):
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def literal(value):
    return (isinstance(value, str) and 0 < len(value) <= 150 and value == value.strip()
            and value[0] not in "=+-@" and not any(unicodedata.category(c)[0] == "C" for c in value))


def atomic(value, *, selector=False):
    """Un único valor. Un selector oficial ya separa sus valores: ahí A/B es el nombre de uno."""
    if not literal(value) or re.search(r"[;|{}\[\]]|,(?!\d)|\s+(?:y|and|or|o)\s+", value, re.I):
        return False
    # Una fracción como 1/2 no equivale a una lista de tallas como S/M.
    return selector or "/" not in re.sub(r"\d+/\d+", "", value)


class Rejected(ValueError):
    """La evidencia no permite formar el grupo; el mensaje es el motivo de revisión."""


def group_rows(context, facts, ids):
    """Una sola tupla de opciones por referencia, con las mismas claves en todo el grupo."""
    try:
        return "", _group(context, facts, ids)
    except Rejected as rejection:
        return str(rejection), []


def _group(context, facts, ids):
    evidence = [e for e in facts.values() if e["kind"] == "variant"]
    methods = {e["method"] for e in evidence}
    if methods not in ({"direct"}, {"model"}):
        raise Rejected("Sin evidencia coherente de variantes")
    if any(facts[k]["kind"] != "variant" for k in ids):
        raise Rejected("Una nota no acredita una combinación")
    if len({e["family"] for e in evidence if e.get("family")}) > 1:
        raise Rejected("Identificadores de familia contradictorios")
    if methods == {"model"}:
        _check_independent_pages(context, evidence)
    records = _combinations(evidence)
    if len(records) < 2 or {facts[k]["ref"] for k in ids} != set(records):
        raise Rejected("Referencias insuficientes o sin citar")
    if context.get("part") and context["part"] not in records:
        raise Rejected("La referencia de origen no está en la familia")
    if methods == {"model"}:
        if len({facts[k]["source"] for k in ids}) < 2:
            raise Rejected("Faltan citas de fichas distintas")
        records = _varying_options(records)
    return [(ref, records[ref]) for ref in sorted(records)]


def _check_independent_pages(context, evidence):
    """Un grupo por modelo requiere una ficha propia y comprobada para cada referencia."""
    references = {}
    for e in evidence:
        references.setdefault(e["source"], set()).add(e["ref"])
    if len(references) < 2 or not context.get("model_checked"):
        raise Rejected("Faltan fichas independientes verificadas por modelo")
    if any(len(refs) > 1 for refs in references.values()):
        raise Rejected("No se puede atribuir una sola referencia a la ficha")
    if any(not e.get("brand") for e in evidence):
        raise Rejected("Ficha sin marca comprobable")


def _combinations(evidence):
    """Opciones por referencia, en el orden de nombres de la primera evidencia."""
    fields, records, by_ref, by_tuple = {}, {}, {}, {}
    for e in evidence:
        options = _options(e)
        if not fields:
            fields = {normalize(name): name for name, _ in e["options"]}
        if fields.keys() != options.keys():
            raise Rejected("Las variantes no comparten las mismas opciones")
        ref = e["ref"]
        key = tuple(normalize(options[field]) for field in fields)
        if by_ref.setdefault(ref, key) != key or by_tuple.setdefault(key, ref) != ref:
            raise Rejected("Referencias o combinaciones contradictorias")
        records.setdefault(ref, [(name, options[k]) for k, name in fields.items()])
    return records


def _options(fact):
    pairs, selector = fact["options"], fact["method"] == "direct" and fact.get("format") == "Magento"
    if not isinstance(pairs, list) or not 1 <= len(pairs) <= (MAX_OFFICIAL if selector else MAX_OPTIONS):
        raise Rejected("El grupo requiere entre 1 y 3 opciones. No se recortan dimensiones.")
    if not literal(fact["ref"]):
        raise Rejected("Referencia incompleta o inválida")
    options = {}
    for pair in pairs:
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or not atomic(pair[0]) or not atomic(pair[1], selector=selector)):
            raise Rejected("Falta un nombre o valor individual de opción")
        name, value = pair
        if normalize(name) in options:
            raise Rejected("Opción repetida")
        options[normalize(name)] = value
    return options


def _varying_options(records):
    """Una especificación compartida por todas las fichas no diferencia variantes."""
    columns = zip(*records.values(), strict=True)
    varying = [i for i, column in enumerate(columns) if len({normalize(value) for _, value in column}) > 1]
    return {ref: [options[i] for i in varying] for ref, options in records.items()}
