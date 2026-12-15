"""Opciones por defecto del portal: cada tecla conserva siempre el mismo significado."""
from dataclasses import dataclass, field

from .commands import EXTERNAL_KINDS


@dataclass(frozen=True)
class Shortcut:
    key: str
    label: str
    actions: list = field(default_factory=list)  # una por archivo compatible


def shortcuts(state, actions):
    """Solo ofrece lo que se puede hacer ahora con los archivos de files/."""
    numbers = [entry["number"] for entry in state["files"]]

    def available(*finders):
        found = (next(filter(None, (find(actions, n) for find in finders)), None) for n in numbers)
        return [action for action in found if action]

    options = [
        Shortcut("1", "Continuar con los pendientes",
                 available(_pilot, _named("investigate_export"), _named("pilot"), _named("research"))),
        Shortcut("2", "Revisar resultados y decidir", available(_named("review_export"))),
        Shortcut("3", "Ver la propuesta", available(_named("proposal"), _named("result"))),
        Shortcut("4", "Ver tiempos y consumo", available(_named("metrics"))),
    ]
    return [*(option for option in options if option.actions),
            Shortcut("5", "Actualizar el panel", [actions["status"]]),
            Shortcut("6", "Ver todas las opciones"),
            Shortcut("0", "Salir")]


def describe(option):
    """Texto de la opción, con lo que falta y si consume cuota."""
    if option.key != "1":
        return option.label
    if len(option.actions) > 1:
        return option.label + " · elegir archivo"
    action = option.actions[0]
    detail = (f"muestra de {action['size']} productos, faltan {action['remaining']}"
              if action["kind"] == "run_mixed_pilot" else "siguiente paso del archivo")
    return f"{option.label} · {detail}" + (" (usa cuota de Codex)" if action["kind"] in EXTERNAL_KINDS else "")


def _named(prefix):
    return lambda actions, number: actions.get(f"{prefix}:{number}")


def _pilot(actions, number):
    """La primera muestra fija del archivo que todavía tiene productos sin terminar."""
    return next((action for key, action in actions.items()
                 if key.startswith(f"run_pilot:{number}:") and action["remaining"]), None)
