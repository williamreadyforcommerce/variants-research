"""Prueba optativa. Solo envía un caso ficticio a la sesión de ChatGPT."""
from review import Codex, validate


def main():
    context = {
        "brand": "Marca Demo",
        "model": "M-01",
        "facts": [
            {"id": "s0-r0", "kind": "variant", "model": "M-01", "ref": "001-RS", "color": "Rojo", "size": "S"},
            {"id": "s0-r1", "kind": "variant", "model": "M-01", "ref": "001-AM", "color": "Azul", "size": "M"},
        ],
        "sources": [{"id": "s0", "status": "ok", "kind": "official"}],
        "available": [],
    }
    result = validate(context, Codex()(context))
    if result[0] != "confirmed" or result[2] != [("001-AM", "Azul", "M"), ("001-RS", "Rojo", "S")]:
        raise SystemExit("La prueba de consola no confirmó exactamente los dos pares ficticios.")
    print("Prueba de consola correcta. Se confirmaron los dos pares ficticios.")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc
