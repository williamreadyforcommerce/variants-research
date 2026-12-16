"""Hojas visibles del export: cada una en CSV y Excel con los mismos valores."""
import hashlib
import logging
from copy import copy
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter

from ..paths import sheets_dir
from .tables import IDS, read_table, write_verified_csv

logger = logging.getLogger(__name__)


def stage(table, lineage, info, folder, name):
    """Prepara y verifica ambos formatos en la carpeta interna, sin publicar ninguno."""
    target = sheets_dir(folder) / name
    staged = [(folder / f"{name}.tmp.csv", target.with_suffix(".csv")), (folder / f"{name}.tmp.xlsx", target.with_suffix(".xlsx"))]
    (csv, _), (excel, _) = staged
    write_verified_csv(table, csv)
    write_excel(table, lineage, info, excel)
    if not read_table(excel).equals(read_table(csv)):
        raise ValueError("La copia Excel no conserva los valores al volver a leerla")
    return staged, {"path": str(staged[0][1]), "xlsx": str(staged[1][1]), "rows": len(table),
                    "sha256": _sha256(csv), "xlsx_sha256": _sha256(excel)}


def publish(staged):
    """Sustituye las hojas. Una abierta en Excel conserva su versión y se actualiza en la siguiente."""
    for temporary, target in staged:
        try:
            temporary.replace(target)
        except PermissionError:
            temporary.unlink(missing_ok=True)
            logger.warning("%s está abierto en otro programa: ciérralo para que se actualice.", target.name)


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_excel(table, lineage, info, target):
    """Copia Excel con identificadores literales y estilos de sus filas de origen."""
    book = Workbook()
    sheet = book.active
    sheet.title = "Propuesta"
    sheet.append(list(table.columns))
    source_book = original = None
    try:
        if Path(info.get("source", "")).suffix.lower() == ".xlsx":
            source_book = load_workbook(info["source"])
            original = source_book.active
            for column, cell in enumerate(original[1], 1):
                sheet.cell(1, column)._style = copy(cell._style)
            for column, dimension in original.column_dimensions.items():
                sheet.column_dimensions[column].width = dimension.width
        for number, (record, origin) in enumerate(zip(table.to_dict("records"), lineage, strict=True), 2):
            source_index = origin.get("source_index")
            if source_index is None:
                source_index = origin.get("copied_from_index", origin.get("template_index"))
            for column, key in enumerate(table.columns, 1):
                cell = sheet.cell(number, column, record[key])
                cell.data_type = "s"
                if key in IDS:
                    cell.number_format = "@"
                if original is not None and source_index is not None:
                    cell._style = copy(original.cell(source_index + 2, column)._style)
        for name, width in (("Status Detail", 70), ("Information source", 65)):
            if name in table.columns:
                sheet.column_dimensions[get_column_letter(table.columns.get_loc(name) + 1)].width = width
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        book.save(target)
    finally:
        if source_book is not None:
            source_book.close()
        book.close()
