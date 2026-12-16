"""Traducción de acciones del portal a órdenes locales; ninguna procede del modelo."""
import sys

from ..paths import PROJECT
from ..policy import literal

EXPORT_MODES = {"inspect_export", "reconcile_export", "investigate_export", "prepare_mixed_pilot",
                "run_mixed_pilot", "review_export", "metrics", "clarify_options", "run_export_batch"}
FILE_KINDS = {"research", "refresh", "pilot", "export"} | EXPORT_MODES
# Consultan sitios externos y usan la cuota de Codex, salvo las acciones marcadas `local`.
EXTERNAL_KINDS = {"research", "refresh", "pilot", "brand", "investigate_export", "run_mixed_pilot",
                  "clarify_options", "run_export_batch"}


def command(action, root=PROJECT):
    """Construye argv desde el registro local de acciones."""
    kind = action["kind"]
    args = [sys.executable, "-u", "-m", "variants_research.main"]
    if kind == "demo":
        return [*args, "--input", str(root / "demo/products.csv"), "--brand=Marca Demo", "--limit=15"]
    if kind == "brand":
        brand = action.get("brand", "").strip()
        if not literal(brand) or len(brand) > 200:
            raise ValueError("Escriba un nombre de marca válido.")
        return [*args, "--brand=" + brand]
    if kind not in FILE_KINDS:
        raise ValueError("Acción sin comando asociado.")
    source = _inside(root / action["input"], root / "files", "La entrada debe existir dentro de files/.")
    args += ["--input", source]
    if kind in EXPORT_MODES:
        return args + _export_options(action, root)
    if kind == "refresh":
        args.append("--refresh")
    elif kind == "pilot":
        args += ["--brand=" + action["brand"], "--limit=" + str(action["limit"])]
    elif kind == "export":
        args += ["--report", _inside(root / action["report"], root / "runs", "El informe debe existir dentro de runs/.")]
    return args


def _export_options(action, root):
    kind = action["kind"]
    options = ["--" + kind.replace("_", "-")]
    if kind == "run_export_batch":
        if action.get("all_pending"):
            options.append("--all-pending")
        else:
            size = action.get("batch_size", 20)
            if type(size) is not int or size < 1:
                raise ValueError("El tamaño del lote debe ser un entero positivo")
            options.append("--batch-size=" + str(size))
    if action.get("slug"):
        options.append("--slug=" + action["slug"])
    if action.get("refresh"):
        options.append("--refresh")
    if action.get("local"):
        options.append("--local")
    if action.get("retry"):
        options.append("--retry-review")
    if kind == "prepare_mixed_pilot":
        options.append("--pilot-size=" + str(action["size"]))
    if kind == "run_mixed_pilot":
        options += ["--pilot-manifest", _inside(root / action["manifest"], root / "runs",
                                                "El manifiesto del piloto debe estar dentro de runs/.")]
    return options


def _inside(path, folder, message):
    path = path.resolve()
    if not path.is_relative_to(folder.resolve()) or not path.is_file():
        raise ValueError(message)
    return str(path)
