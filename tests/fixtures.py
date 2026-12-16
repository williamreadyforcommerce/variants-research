"""Constructores compartidos de datos ficticios; no dependen de módulos de prueba."""
from variants_research.exports.tables import COLUMNS, read_table
from variants_research.review import decision


def business_records(path):
    """Las pruebas de conservación comparan datos del catálogo, sin la nueva metadata Status."""
    return read_table(path).drop(columns=["Status", "Status Detail", "Information source"], errors="ignore").to_dict("records")


def row(**values):
    return {**dict.fromkeys(COLUMNS, ""), **values}


def single(slug="one", ref="001", sku="APL000001", **extra):
    return row(Slug=slug, Title="General " + slug, Brands="Marca", SKU=sku,
               **{"Part Numbers": ref, "Barcodes": "000009", **extra})


def parent(slug="family", refs=("001", "002"), **extra):
    rows = [row(Slug=slug, Title="General", Brands="Marca", **extra)]
    base = "APL" + refs[0].zfill(6)
    rows += [row(Slug=slug, Title="Anterior " + ref, SKU=f"{base}-V{number}",
                 **{"Part Numbers": ref, "Barcodes": "000" + ref,
                    "Option 1 Name": "Color", "Option 1 Value": "Old-" + ref})
             for number, ref in enumerate(refs, 1)]
    return rows


def report(refs=("001", "002"), model="Modelo", family="F", **extra):
    facts = [dict(kind="variant", brand="Marca", model=model, ref=ref, method="direct",
                  id=ref, source="s", family=family, options=[["Color", "Color-" + ref]]) for ref in refs]
    return {"status": "confirmed", "product": {"Brands": "Marca", "Part Numbers": refs[0]},
            "evidence": {"brand": "Marca", "part": refs[0], "model": model, "facts": facts, "sources": []},
            "decision": decision("confirmed", "Evidencia ficticia", list(refs)), **extra}


