"""Proyección de una familia confirmada al formato observado en el export de Apollo."""
import csv
import json
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from .actions import with_action
from .catalog import MAX_OPTIONS
from .policy import atomic, literal, normalize
from .review import validate

OPTIONS = [f"Option {i} {kind}" for i in range(1, MAX_OPTIONS + 1) for kind in ("Name", "Value")]
IDS = ["SKU", "Part Numbers", "Barcodes"]
BASE_COLUMNS = ["Slug", "Title", *OPTIONS, "Brands", *IDS]
COLUMNS = [*BASE_COLUMNS, "Action"]


def read_table(path, *, numeric=()):
    """Lee todas las columnas sin inferir tipos ni descartar filas del export."""
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            sample = stream.read(8192)
            stream.seek(0)
            candidates = [delimiter for delimiter in (",", ";", "\t")
                          if set(BASE_COLUMNS) <= set(next(csv.reader([sample.splitlines()[0]], delimiter=delimiter), []))] if sample else []
            if len(candidates) != 1:
                raise ValueError("No se reconocen los encabezados y separador del export.")
            reader = csv.reader(stream, delimiter=candidates[0], strict=True)
            keys = next(reader, [])
            if len(set(keys)) != len(keys) or not all(literal(k) for k in keys):
                raise ValueError("Encabezados duplicados o inválidos.")
            records = []
            for row in reader:
                if len(row) != len(keys):
                    raise ValueError(f"Fila CSV {reader.line_num} con cantidad de columnas incompatible.")
                records.append(row)
        return with_action(pd.DataFrame(records, columns=keys, dtype=str))
    if path.suffix.lower() != ".xlsx":
        raise ValueError("Use un export CSV UTF-8 o XLSX.")
    book = load_workbook(path, read_only=True)
    try:
        if len(book.worksheets) != 1:
            raise ValueError("Se requiere una hoja de productos.")
        sheet = book.worksheets[0]
        sheet.reset_dimensions()
        rows = sheet.iter_rows()
        keys = [c.value for c in next(rows, ())]
        if (len(keys) != len(set(keys)) or not all(literal(k) for k in keys)
                or not set(BASE_COLUMNS) <= set(keys)):
            raise ValueError("Faltan columnas del export o hay encabezados duplicados.")
        records = []
        for row in rows:
            if not any(c.value is not None for c in row):
                continue
            if len(row) > len(keys):
                raise ValueError("Datos sin encabezado.")
            record = dict.fromkeys(keys, "")
            for key, cell in zip(keys, row, strict=False):
                if cell.value is None:
                    continue
                if cell.data_type != "s" and not (key in numeric and cell.data_type == "n"):
                    raise ValueError(f"Tipo no permitido en {cell.coordinate}. Conserve identificadores como texto.")
                record[key] = str(cell.value)
            records.append(record)
    finally:
        book.close()
    return with_action(pd.DataFrame(records, columns=keys, dtype=str))


def field_roles(mapping=None):
    roles = json.loads(Path(mapping).read_text(encoding="utf-8")) if mapping else {}
    if not isinstance(roles, dict) or any(v not in ("parent", "retail") for v in roles.values()):
        raise ValueError("Cada columna adicional requiere el rol parent o retail.")
    return roles


def read_export(path, mapping=None):
    roles = field_roles(mapping)
    frame = read_table(path, numeric=roles)
    if set(frame.columns) - set(COLUMNS) - {"Status"} != set(roles):
        raise ValueError("Clasifique las columnas adicionales con --fields antes de convertir.")
    return frame, [k for k in roles if roles[k] == "retail"]


def pairs(row):
    result = []
    for i in range(0, len(OPTIONS), 2):
        name, value = row[OPTIONS[i]], row[OPTIONS[i + 1]]
        if name or value:
            if len(result) != i // 2 or not atomic(name) or not atomic(value):
                raise ValueError("Opciones incompletas o discontinuas.")
            result.append((name, value))
    return result


def family(frame, brand, part, variants, retail=()):
    """Conserva el orden de los hijos y agrega solo referencias nuevas al final."""
    if not literal(part) or not literal(brand):
        raise ValueError("Falta la referencia o marca de origen.")
    matches = []
    for slug, group in frame.groupby("Slug", sort=False):
        if (part in group["Part Numbers"].values
                and normalize(group.iloc[0]["Brands"]) == normalize(brand)):
            matches.append((slug, group.to_dict("records")))
    if len(matches) != 1 or not literal(matches[0][0]):
        raise ValueError("No se pudo vincular la referencia con un único Slug de la marca.")
    slug, records = matches[0]
    parent, *children = records
    specific = [*IDS, *retail]
    if pairs(parent) or not parent["Title"].strip():
        raise ValueError("Primera fila sin título general o con opciones.")
    single = not children
    if not single and any(parent[k] for k in specific):
        raise ValueError("El parent contiene identificadores o datos de retail.")
    if single and len(variants) < 2:
        raise ValueError("Se necesitan al menos dos referencias para convertir un single.")

    names, by_ref, combinations = {}, {}, {}

    def register(ref, options):
        if not literal(ref) or not 1 <= len(options) <= MAX_OPTIONS:
            raise ValueError("Referencia u opciones inválidas.")
        values = {}
        for name, value in options:
            if not atomic(name) or not atomic(value) or normalize(name) in values:
                raise ValueError("Nombre o valor inválido o repetido.")
            values[normalize(name)] = value
        if not names:
            names.update((normalize(k), k) for k, _ in options)
        if names.keys() != values.keys():
            raise ValueError("Las dimensiones difieren de las de la familia.")
        key = tuple(normalize(values[k]) for k in names)
        if combinations.setdefault(key, ref) != ref or by_ref.setdefault(ref, key) != key:
            raise ValueError("Conflicto de referencia o combinación.")
        return [(names[k], values[k]) for k in names]

    for child in children:
        ref = child["Part Numbers"]
        if ref in by_ref or child["Brands"] or not child["Title"].strip():
            raise ValueError("Hijo duplicado, sin título o con marca fuera del parent.")
        register(ref, pairs(child))
    if not single and part not in by_ref:
        raise ValueError("La referencia de origen no pertenece a los hijos.")
    if part not in {ref for ref, _ in variants}:
        raise ValueError("La evidencia no incluye el producto investigado.")
    existing = set(by_ref)
    for ref, options in sorted(variants, key=lambda pair: pair[0] != part):
        ordered = register(ref, options)
        if ref in existing:
            continue
        if ref != part and ref in frame["Part Numbers"].values:
            raise ValueError("La referencia ya figura en otra familia. Revisar antes de agregar.")
        child = dict.fromkeys(frame.columns, "")
        child.update({"Slug": slug, "Part Numbers": ref,
                      "Title": " / ".join(value for _, value in ordered)})
        for i, (name, value) in enumerate(ordered):
            child[OPTIONS[2*i]], child[OPTIONS[2*i+1]] = name, value
        if single and ref == part:
            for k in specific:
                child[k], parent[k] = parent[k], ""
        children.append(child)
        existing.add(ref)
    return pd.DataFrame([parent, *children], columns=frame.columns, dtype=str)


def export_family(path, report, target, mapping=None):
    frame, retail = read_export(path, mapping)
    out = frame.iloc[:0]
    if report.get("status") == "confirmed":
        evidence = report["evidence"]
        status, reason, variants = validate(evidence, report["decision"])
        if status != "confirmed":
            raise ValueError(reason)
        # La salida pública usa el mismo contrato Action que el export mixto.
        from .actions import plan_actions
        from .catalog import digest
        from .export_workflow import inventory
        groups = inventory(frame)
        groups["field_roles"] = field_roles(mapping)
        from .audit import save
        proof_path = target.with_suffix(".evidence.json")
        save(proof_path, report)
        claims = [{"brand": evidence["brand"],
            "key": digest([evidence["brand"], evidence["model"]]), "model": evidence["model"],
            "variants": dict(variants), "report": str(proof_path.resolve())}]
        rows, lineage, operations = plan_actions(frame, groups, claims)
        if not any(op["status"] == "proposed" for op in operations):
            raise ValueError("No se pudo preparar una familia con evidencia completa")
        import hashlib

        from .audit import apply_review, save
        groups["sha256"] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        rows, lineage, operations, ledger, cases = apply_review(frame, groups, rows, lineage, operations, claims, target.parent)
        out = pd.DataFrame(rows, columns=[*frame.columns, *([] if "Status" in frame.columns else ["Status"])], dtype=str)
    tmp = target.with_suffix(".csv.tmp")
    out.to_csv(tmp, index=False, encoding="utf-8-sig", quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    restored = pd.read_csv(tmp, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if not restored.equals(out.reset_index(drop=True)):
        raise ValueError("La verificación del CSV falló.")
    tmp.replace(target)
    if report.get("status") == "confirmed":
        save(target.parent / "status.json", ledger)
        save(target.parent / "cases.json", cases)
    return len(out)
