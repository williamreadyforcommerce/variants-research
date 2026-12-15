"""Punto de entrada de la prueba integral."""
import argparse
import csv
import logging
import sqlite3
from pathlib import Path

from browser import Browser, FIXTURES, demo_sources
from catalog import DEMO, digest, sample
from pipeline import run
from review import simulated


def demo_revision():
    inputs = [DEMO / name for name in sorted(FIXTURES.values())]
    inputs += [DEMO.parent / name for name in ("browser.py", "review.py", "pipeline.py", "catalog.py")]
    return digest(["simulated", [(path.name, path.read_text(encoding="utf-8")) for path in inputs]])


def main(argv=None):
    cli = argparse.ArgumentParser(description="Variantes de Apollo · prueba ficticia sin conexión")
    cli.add_argument("--input", required=True, type=Path, help="Ruta del CSV de prueba")
    cli.add_argument("--brand", required=True, help="Marca del ensayo")
    cli.add_argument("--limit", type=int, help="Entre 10 y 20 productos")
    args = cli.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        products = sample(args.input, args.brand, args.limit)
        with Browser(FIXTURES, fixtures=FIXTURES, pause=0) as browser:
            result = run(products, demo_sources, browser, simulated, Path("runs"), demo_revision())
    except KeyboardInterrupt:
        logging.warning("Proceso interrumpido. Repita el mismo comando para reanudar.")
        return 130
    except (OSError, ValueError, RuntimeError, sqlite3.Error, csv.Error) as exc:
        logging.error("%s", exc)
        return 2
    print(f"PRUEBA FICTICIA | Sin importación al PIM | {len(products)} productos")
    for key, label in (("confirmed", "Con variantes"), ("single", "Configuración única"),
                       ("review", "Por revisar")):
        ids = result["groups"][key]
        print(f"{label} ({len(ids)})  {', '.join(ids)}")
    stats = result["stats"]
    print(f"{result['rows']} filas de prueba · {stats['page']} páginas nuevas · "
          f"{stats['decision']} decisiones simuladas nuevas · {stats['resumed']} recuperados")
    print(result["csv"])
    print(result["db"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
