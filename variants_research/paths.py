"""Ubicaciones del proyecto; importar el paquete no crea archivos ni directorios."""
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
PACKAGE = Path(__file__).resolve().parent
DEMO = PROJECT / "demo"
RULES = PROJECT / "reglas" / "variantes.json"


def cache_dir(root):
    return Path(root) / "cache"


def export_dir(root, identity):
    return Path(root) / "exports" / ("export-" + identity)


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
