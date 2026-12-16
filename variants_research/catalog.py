"""Lectura de CSV como texto y salida de ensayo de hasta tres dimensiones."""
import csv
import hashlib
import json
from dataclasses import dataclass

import pandas as pd

from .paths import DEMO

HEADERS = ["id_prueba", "marca_prueba", "modelo_prueba", "alterno_prueba"]
MAX_OPTIONS = 3
MAX_OFFICIAL = 8  # opciones que se leen de un selector oficial antes de unirlas en tres
OUT = ["sku_origen_prueba", "modelo_prueba", "referencia_prueba"]
for slot in range(1, MAX_OPTIONS + 1):
    OUT.extend([f"Variant Option {slot}", f"Variant Value {slot}"])
OUT.append("Action")


def digest(value):
    blob = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


@dataclass(frozen=True)
class Product:
    sku: str
    brand: str
    model: str
    alternate: str
    part: str = ""


def read_csv(path, brand):
    if path.suffix.lower() != ".csv":
        raise ValueError("Falta acordar el lector del export local. Solo se admite el CSV ficticio.")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        if next(rows, None) != HEADERS or any(len(r) != len(HEADERS) for r in rows):
            raise ValueError("Entrada incompatible con el ejemplo. No se ha definido el formato PIM.")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False, encoding="utf-8-sig")
    subset = frame.loc[frame["marca_prueba"].str.casefold() == brand.strip().casefold()]
    if subset.empty:
        raise ValueError("La marca no aparece en la entrada.")
    products = [Product(*row) for row in subset.itertuples(index=False, name=None)]
    if any(not p.sku.strip() or not p.model.strip() for p in products):
        raise ValueError("Falta un identificador del ensayo.")
    if len({p.sku for p in products}) != len(products):
        raise ValueError("Hay SKU duplicados. Resolver la agrupación antes de procesar.")
    return sorted(products, key=lambda p: p.sku)


def sample(path, brand, limit):
    if limit is not None and not 10 <= limit <= 20:
        raise ValueError("El piloto usa --limit entre 10 y 20.")
    if path.resolve() != (DEMO / "products.csv").resolve() or brand.casefold().strip() != "marca demo":
        raise ValueError("Piloto real pendiente del export local y del perfil de marca. Use demo/products.csv y 'Marca Demo'.")
    products = read_csv(path, brand)
    if not 10 <= len(products) <= 20:
        raise ValueError("La prueba exige de 10 a 20 productos. Lote completo deshabilitado.")
    return products[:limit]


def local_sample(path, brand, limit, profile):
    """Usa un mapa local explícito para una muestra ya seleccionada. No infiere campos."""
    if path.suffix.lower() != ".csv" or limit is None or not 10 <= limit <= 20:
        raise ValueError("El piloto requiere un CSV local y un límite de 10 a 20 productos.")
    if profile.get("brand") != brand or profile.get("approved_pilot") is not True:
        raise ValueError("Marca o piloto sin validar en el perfil local.")
    mapping = profile.get("columns")
    if (not isinstance(mapping, dict) or not {"sku", "model", "brand"} <= mapping.keys()
            or set(mapping) - {"sku", "model", "brand", "alternate", "part"}
            or any(not isinstance(v, str) or not v.strip() for v in mapping.values())
            or len(set(mapping.values())) != len(mapping)):
        raise ValueError("El perfil no identifica columnas distintas de SKU, marca y modelo.")
    selected = profile.get("pilot_skus")
    if (not isinstance(selected, list) or not limit <= len(selected) <= 20
            or not all(isinstance(v, str) and v.strip() for v in selected)
            or len(set(selected)) != len(selected)):
        raise ValueError("Se requiere una lista fija de SKU únicos para el piloto.")
    delimiter = profile.get("delimiter", ",")
    if delimiter not in (",", ";", "\t"):
        raise ValueError("Separador sin configurar.")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, delimiter=delimiter, strict=True)
        columns = next(reader, [])
        if (not set(mapping.values()) <= set(columns) or len(set(columns)) != len(columns)
                or any(len(row) != len(columns) for row in reader)):
            raise ValueError("El archivo no coincide con el mapa de columnas.")
    table = pd.read_csv(path, sep=delimiter, dtype=str, keep_default_na=False, na_filter=False,
                        encoding="utf-8-sig", usecols=list(mapping.values()))
    table = table.rename(columns={v: k for k, v in mapping.items()})
    subset = table.loc[(table["brand"] == brand) & table["sku"].isin(selected)]
    if len(subset) != len(selected) or set(subset["sku"]) != set(selected):
        raise ValueError("Hay SKU ausentes o repetidos en la marca. Revisar las familias.")
    products = {}
    for row in subset.to_dict("records"):
        product = Product(**{"alternate": "", **row})
        if not product.model.strip() or ("part" in mapping and not product.part.strip()):
            raise ValueError("La muestra contiene modelos o referencias vacías.")
        products[product.sku] = product
    return [products[sku] for sku in selected[:limit]]


def output_row(sku, model, ref, options):
    if not 1 <= len(options) <= MAX_OPTIONS:
        raise ValueError("Cantidad de opciones inválida. No se truncará el grupo.")
    values = [value for pair in options for value in pair]
    return [sku, model, ref, *values, *([""] * (2 * MAX_OPTIONS - len(values))), "New Product"]


def write_csv(target, records):
    temporary = target.with_suffix(".csv.tmp")
    with temporary.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(OUT)
        writer.writerows(records)
    temporary.replace(target)
