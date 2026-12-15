"""Opciones por defecto del portal: cada tecla conserva siempre el mismo significado."""
from dataclasses import dataclass, field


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
        Shortcut("1", "Continuar sin IA", available(_pilot("run_pilot_local"), _named("investigate_local"))),
        Shortcut("2", "Continuar con Codex",
                 available(_named("clarify_options"), _pilot("run_pilot"), _named("investigate_export"),
                           _named("pilot"), _named("research"))),
        Shortcut("3", "Revisar resultados y decidir", available(_named("review_export"))),
        Shortcut("4", "Ver la propuesta", available(_named("proposal"), _named("result"))),
        Shortcut("5", "Ver tiempos y consumo", available(_named("metrics"))),
    ]
    return [*(option for option in options if option.actions),
            Shortcut("6", "Actualizar el panel", [actions["status"]]),
            Shortcut("7", "Ver todas las opciones"),
            Shortcut("0", "Salir")]


def describe(option):
    """Texto de la opción, con lo que falta y si consume cuota."""
    if option.key not in {"1", "2"}:
        return option.label
    if len(option.actions) > 1:
        return option.label + " · elegir archivo"
    action = option.actions[0]
    if action["kind"] == "clarify_options":
        parts = ((action["products"], "agrupación de {} producto"), (action["groups"], "nombres de opción de {} grupo"))
        detail = "revisar " + " y ".join(text.format(n) + "s" * (n > 1) for n, text in parts if n)
    elif action["kind"] == "run_mixed_pilot":
        detail = f"muestra de {action['size']} productos, faltan {action['remaining']}"
    else:
        detail = "siguiente paso del archivo"
    return f"{option.label} · {detail} " + ("(no usa cuota)" if action.get("local") else "(usa cuota)")


def _named(prefix):
    return lambda actions, number: actions.get(f"{prefix}:{number}")


def _pilot(prefix):
    """La primera muestra fija del archivo que todavía tiene productos sin terminar."""
    return lambda actions, number: next((action for key, action in actions.items() if key.startswith(
        f"{prefix}:{number}:") and action["remaining"]), None)
