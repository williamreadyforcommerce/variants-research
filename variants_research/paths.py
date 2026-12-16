"""Ubicaciones del proyecto; importar el paquete no crea archivos ni directorios."""
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
PACKAGE = Path(__file__).resolve().parent
DEMO = PROJECT / "demo"
RULES = PROJECT / "reglas" / "variantes.json"
DATA = "datos"  # lo interno de cada export; a su lado solo quedan las hojas para la persona


def cache_dir(root):
    return Path(root) / "cache"


def export_dir(root, identity):
    """Carpeta interna del export. Las hojas se publican en `sheets_dir`."""
    return Path(root) / "exports" / ("export-" + identity) / DATA


def sheets_dir(folder):
    """Carpeta visible de las hojas; un trabajo aislado guarda las suyas junto a sus datos."""
    folder = Path(folder)
    return folder.parent if folder.name == DATA else folder


def evidence_dir(root, identity):
    return Path(root) / "evidence" / identity


def portal_dir(root):
    return Path(root) / "state" / "portal"


def evidence_files(root):
    """Solo evidencias vivas; nunca recorrer archivos históricos ni diagnósticos."""
    root = Path(root).resolve()
    excluded = {"archive", "telemetry", "cache", "state", "maintenance"}
    paths = []
    if not root.is_dir():
        return paths
    for path in root.rglob("informe.json"):
        relative = path.relative_to(root)
        if not any(part in excluded for part in relative.parts) and not path.is_symlink():
            paths.append(path)
    return sorted(paths)
