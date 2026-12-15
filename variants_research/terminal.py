"""Portal conversacional local. Codex propone acciones; Python valida y ejecuta."""
import os
import sys
import threading
from contextlib import contextmanager

from .paths import PROJECT

ROOT = PROJECT
class Screen:
    def __init__(self):
        self.color = sys.stdout.isatty() and "NO_COLOR" not in os.environ and os.environ.get("TERM") != "dumb"
        if self.color and os.name == "nt":
            import ctypes
            handle = ctypes.windll.kernel32.GetStdHandle(-11)
            mode = ctypes.c_ulong()
            if ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                ctypes.windll.kernel32.SetConsoleMode(handle, mode.value | 4)

    def say(self, text="", color="36"):
        print(f"\033[{color}m{text}\033[0m" if self.color else text, flush=True)

    def panel(self, state, session):
        self.say("\n  ╭────────────────────────────────────────────────────────╮")
        self.say("  │  V / R     VARIANTS RESEARCH                           │")
        self.say("  │  Portal de investigación · Apollo                     │")
        self.say("  ╰────────────────────────────────────────────────────────╯")
        self.say("\n  01 CONTEXTO   →   02 INTENCIÓN   →   03 EJECUCIÓN   →   04 RESULTADOS", "90")
        self.say(f"\n  Codex · {session}", "32" if session == "sesión ChatGPT activa" else "33")
        self.say("  Solo CSV de prueba · los resultados quedan en runs/", "90")
        if not state["files"]:
            self.say("\n  No hay archivos en files/. Añade un XLSX o un CSV para empezar.", "33")
        for entry in state["files"]:
            self.say(f"\n  {entry['number']}. {entry['path']}", "97")
            self.say(f"     {entry['rows']} filas · {', '.join(entry['brands']) or 'marca por definir'} · {entry['status']}", "90")
            self.say(f"     {entry['capability']}", "90")
            if entry.get("reason"):
                self.say(f"     {entry['reason'][:240]}", "90")
            if "verified_references" in entry:
                self.say(f"     {entry['verified_references']} referencias del archivo con evidencia guardada", "90")
            if entry.get("report"):
                self.say(f"     Informe: {entry['report']}", "90")
            if entry.get("export_counts"):
                counts = entry["export_counts"]
                self.say(f"     {counts['products']} productos · {counts['singles']} singles · {counts['parents']} parents · {counts['children']} hijas", "90")
                self.say(f"     {counts['eligible']} elegibles para ensayo · {counts['blocked']} requieren revisar estructura", "90")
            if entry.get("proposal"):
                self.say(f"     Propuesta: {entry['proposal']} · {entry['plan']}", "90")
            if entry.get("status_counts"):
                from .audit import LABELS
                self.say("     Status: " + " · ".join(f"{LABELS[key]}: {value}" for key, value in entry["status_counts"].items()), "90")
        if state["runs"]:
            self.say(f"\n  {len(state['runs'])} lotes guardados · consulta estado para ver sus contadores.", "90")
        if state["reports"]:
            self.say(f"  {len(state['reports'])} informes de investigación disponibles en resultados.", "90")
        for brand in state["brands"]:
            self.say(f"  Marca: {brand['brand']} · {brand['status']} · comprobación {brand['checked_at']} UTC", "90")
        if state["warnings"]:
            for warning in state["warnings"]:
                self.say("  Aviso: " + warning, "33")
        self.say("\n  ¿Qué quieres hacer?", "97")
        self.say('  Ejemplo: «Continuemos la investigación del primer archivo».', "90")
        self.say("  menú · estado · resultados · roadmap · ayuda · sesión · salir\n", "90")


@contextmanager
def busy(screen, label):
    screen.say("  " + label, "90")
    stop = threading.Event()
    def pulse():
        elapsed = 0
        while not stop.wait(15):
            elapsed += 15
            screen.say(f"  En proceso · {elapsed}s · Ctrl+C para interrumpir", "90")
    thread = threading.Thread(target=pulse, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()


