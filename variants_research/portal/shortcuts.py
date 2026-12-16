"""Opciones por defecto del portal: cada tecla conserva siempre el mismo significado."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Shortcut:
    key: str
    label: str
    actions: list = field(default_factory=list)  # una por archivo compatible


def shortcuts(state, actions):
    """Dos modos; el alcance se elige después de seleccionar el archivo."""
    sources = [action["input"] for key, action in actions.items() if key.startswith("inspect_export:")]
    return [Shortcut(key, label, [{"kind": "run_export_batch", "input": source,
                                 "local": local, "label": label + " · " + source}
                                for source in sources])
            for key, label, local in (("1", "Script sin IA", True), ("2", "Script con IA asistente", False))]


def describe(option):
    return option.label
