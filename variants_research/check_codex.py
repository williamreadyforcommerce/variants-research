"""Prueba optativa con la sesión de ChatGPT y una única familia ficticia."""
from .codex import Codex
from .policy import load_rules
from .review import validate


def main():
    context = {
        "official_site": {"brand": "Marca Demo", "status": "approved", "formats": ["JSON-LD"],
                          "methods": ["model"], "options": ["Color"]},
        "brand": "Marca Demo", "model": "M-10", "model_checked": True, "rules": load_rules(),
        "facts": [{"id": key + "-r0", "source": key, "kind": "variant", "method": "model",
                   "model": "M-10", "brand": "Marca Demo", "family": "Familia M-10",
                   "ref": ref, "options": [["Color", value]]}
                  for key, ref, value in (("s0", "010-B", "Black"), ("s1", "010-W", "White"))],
        "sources": [{"id": key, "status": "ok", "kind": "official", "stage": "listing"}
                    for key in ("s0", "s1")],
        "available": [],
    }
    result = validate(context, Codex()(context))
    if result[0] != "confirmed" or result[2] != [
        ("010-B", [("Color", "Black")]), ("010-W", [("Color", "White")])
    ]:
        raise SystemExit("La prueba de consola no confirmó exactamente los dos pares ficticios.")
    print("Se confirmaron dos fichas ficticias del mismo modelo con una opción.")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc
