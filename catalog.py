"""Lector del contrato de ensayo. El perfil real se definirá con el export local."""
import csv
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

DEMO = Path(__file__).resolve().parent / "demo"
HEADERS = ["id_prueba", "marca_prueba", "modelo_prueba", "alterno_prueba"]
OUT = ["sku_origen_prueba", "modelo_prueba", "referencia_prueba", "color_prueba", "talla_prueba"]


def digest(value):
    blob = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


@dataclass(frozen=True)
class Product:
    sku: str
    brand: str
    model: str
    alternate: str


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


def write_csv(target, records):
    temporary = target.with_suffix(".csv.tmp")
    with temporary.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(OUT)
        writer.writerows(records)
    temporary.replace(target)
