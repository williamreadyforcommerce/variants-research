"""Reglas persistentes y controles que ninguna respuesta de IA puede desactivar."""
import json
import re
import unicodedata
from pathlib import Path

from catalog import MAX_OPTIONS

FILE = Path(__file__).resolve().parent / "reglas" / "variantes.json"


def load_rules(path=FILE):
    rules = json.loads(path.read_text(encoding="utf-8"))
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


def atomic(value):
    if not literal(value) or re.search(r"[;|{}\[\]]|,(?!\d)|\s+(?:y|and|or|o)\s+", value, re.I):
        return False
    # Una fracción como 1/2 no equivale a una lista de tallas como S/M.
    return "/" not in re.sub(r"\d+/\d+", "", value)


def group_rows(context, facts, ids):
    """Una sola tupla de opciones por referencia, con las mismas claves en todo el grupo."""
    def reject(reason):
        return reason, []

    evidence = [e for e in facts.values() if e["kind"] == "variant"]
    methods = {e["method"] for e in evidence}
    if methods not in ({"direct"}, {"model"}):
        return reject("Sin evidencia coherente de variantes")
    if any(facts[k]["kind"] != "variant" for k in ids):
        return reject("Una nota no acredita una combinación")
    if len({e["family"] for e in evidence if e.get("family")}) > 1:
        return reject("Identificadores de familia contradictorios")
    if methods == {"model"}:
        origins = {e["source"] for e in evidence}
        if len(origins) < 2 or not context.get("model_checked"):
            return reject("Faltan fichas independientes verificadas por modelo")
        for origin in origins:
            if len({e["ref"] for e in evidence if e["source"] == origin}) > 1:
                return reject("No se puede atribuir una sola referencia a la ficha")
        if any(not e.get("brand") for e in evidence):
            return reject("Ficha sin marca comprobable")
    fields = {}
    by_ref, by_tuple = {}, {}
    records = {}
    for e in evidence:
        pairs = e["options"]
        if not isinstance(pairs, list) or not 1 <= len(pairs) <= MAX_OPTIONS:
            return reject("El grupo requiere entre 1 y 3 opciones. No se recortan dimensiones.")
        if not literal(e["ref"]):
            return reject("Referencia incompleta o inválida")
        options = {}
        for pair in pairs:
            if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                    or not atomic(pair[0]) or not atomic(pair[1])):
                return reject("Falta un nombre o valor individual de opción")
            name, value = pair
            key = normalize(name)
            if key in options:
                return reject("Opción repetida")
            options[key] = value
        if not fields:
            fields = {normalize(name): name for name, _ in pairs}
        if fields.keys() != options.keys():
            return reject("Las variantes no comparten las mismas opciones")
        ref = e["ref"]
        key = tuple(normalize(options[field]) for field in fields)
        if (by_ref.setdefault(ref, key) != key or by_tuple.setdefault(key, ref) != ref):
            return reject("Referencias o combinaciones contradictorias")
        records.setdefault(ref, [(name, options[k]) for k, name in fields.items()])
    if len(records) < 2 or {facts[k]["ref"] for k in ids} != set(records):
        return reject("Referencias insuficientes o sin citar")
    if context.get("part") and context["part"] not in records:
        return reject("La referencia de origen no está en la familia")
    if methods == {"model"}:
        if len({facts[k]["source"] for k in ids}) < 2:
            return reject("Faltan citas de fichas distintas")
        # Una especificación compartida por todas las fichas no diferencia variantes.
        varying = [i for i in range(len(fields)) if len({key[i] for key in by_tuple}) > 1]
        records = {ref: [options[i] for i in varying] for ref, options in records.items()}
    return "", [(ref, records[ref]) for ref in sorted(records)]
