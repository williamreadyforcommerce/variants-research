"""Columnas del export de Apollo y lectura/escritura literal de sus tablas."""
import csv
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from ..catalog import MAX_OPTIONS
from ..policy import atomic, literal
from ..storage import read_json

OPTIONS = [f"Option {i} {kind}" for i in range(1, MAX_OPTIONS + 1) for kind in ("Name", "Value")]
IDS = ["SKU", "Part Numbers", "Barcodes"]
BASE_COLUMNS = ["Slug", "Title", *OPTIONS, "Brands", *IDS]
COLUMNS = [*BASE_COLUMNS, "Action"]
REPORTED = ("Status", "Status Detail", "Information source")  # no acreditan avance recibido
ACTION_VALUES = {"", "New Product", "Delete", "No Change", "Re-Create"}
# Valores que no expresan una operación pendiente de aplicar en el PIM.
SETTLED_ACTIONS = {"", "No Change"}


def with_action(frame):
    frame = frame.copy()
    if "Action" not in frame.columns:
        frame["Action"] = ""
    if any(value not in ACTION_VALUES for value in frame["Action"]):
        raise ValueError("Action solo admite New Product, Delete, No Change, Re-Create o vacío pendiente")
    return frame


def read_table(path, *, numeric=()):
    """Lee todas las columnas sin inferir tipos ni descartar filas del export."""
    path = Path(path)
    readers = {".csv": _read_csv, ".xlsx": _read_xlsx}
    reader = readers.get(path.suffix.lower())
    if reader is None:
        raise ValueError("Use un export CSV UTF-8 o XLSX.")
    keys, records = reader(path, numeric)
    return with_action(pd.DataFrame(records, columns=keys, dtype=str))


def _delimiter(sample):
    first = sample.splitlines()[0] if sample else ""
    candidates = [delimiter for delimiter in (",", ";", "\t")
                  if set(BASE_COLUMNS) <= set(next(csv.reader([first], delimiter=delimiter), []))]
    if len(candidates) != 1:
        raise ValueError("No se reconocen los encabezados y separador del export.")
    return candidates[0]


def _read_csv(path, _numeric):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        sample = stream.read(8192)
        stream.seek(0)
        reader = csv.reader(stream, delimiter=_delimiter(sample), strict=True)
        keys = next(reader, [])
        if len(set(keys)) != len(keys) or not all(literal(k) for k in keys):
            raise ValueError("Encabezados duplicados o inválidos.")
        records = []
        for row in reader:
            if len(row) != len(keys):
                raise ValueError(f"Fila CSV {reader.line_num} con cantidad de columnas incompatible.")
            records.append(row)
    return keys, records


def _read_xlsx(path, numeric):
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
        records = [_xlsx_record(keys, row, numeric) for row in rows
                   if any(c.value is not None for c in row)]
    finally:
        book.close()
    return keys, records


def _xlsx_record(keys, row, numeric):
    if len(row) > len(keys):
        raise ValueError("Datos sin encabezado.")
    record = dict.fromkeys(keys, "")
    # openpyxl omite las celdas vacías del final: la fila puede ser más corta.
    for key, cell in zip(keys, row, strict=False):
        if cell.value is None:
            continue
        if cell.data_type != "s" and not (key in numeric and cell.data_type == "n"):
            raise ValueError(f"Tipo no permitido en {cell.coordinate}. Conserve identificadores como texto.")
        record[key] = str(cell.value)
    return record


def field_roles(mapping=None):
    roles = read_json(mapping) if mapping else {}
    if not isinstance(roles, dict) or any(v not in ("parent", "retail") for v in roles.values()):
        raise ValueError("Cada columna adicional requiere el rol parent o retail.")
    return roles


def unclassified_columns(columns, roles):
    """Las columnas adicionales y sus roles deben coincidir exactamente."""
    return set(columns) - set(COLUMNS) - set(REPORTED) != set(roles)


def role_columns(roles, role):
    return [column for column, value in roles.items() if value == role]


def option_fields(options):
    """Proyecta los pares de opción sobre las columnas fijas, vaciando las sobrantes."""
    fields = dict.fromkeys(OPTIONS, "")
    for slot, (name, value) in enumerate(options):
        fields[OPTIONS[2 * slot]], fields[OPTIONS[2 * slot + 1]] = name, value
    return fields


def pairs(row):
    result = []
    for i in range(0, len(OPTIONS), 2):
        name, value = row[OPTIONS[i]], row[OPTIONS[i + 1]]
        if name or value:
            if len(result) != i // 2 or not atomic(name) or not atomic(value):
                raise ValueError("Opciones incompletas o discontinuas.")
            result.append((name, value))
    return result


def proposal_table(rows, columns):
    """Tabla de salida con las columnas de origen y el estado del programa al final si falta."""
    return pd.DataFrame(rows, columns=[*columns, *(name for name in REPORTED if name not in columns)], dtype=str).fillna("")


def write_verified_csv(table, temporary):
    """Escribe el CSV temporal y comprueba que se recuperan los mismos valores."""
    table.to_csv(temporary, index=False, encoding="utf-8-sig", quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    restored = pd.read_csv(temporary, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if not restored.equals(table.reset_index(drop=True)):
        raise ValueError("El CSV no conserva los valores al volver a leerlo")
