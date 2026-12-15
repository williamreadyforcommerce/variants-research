"""Salida de terminal: colores, panel de contexto e indicador de actividad."""
import os
import sys
import threading
from contextlib import contextmanager

from ..exports.status import LABELS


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


def read_command(prompt, keys):
    """Una tecla de `keys` responde al instante; cualquier otra empieza una frase terminada en Enter."""
    if os.name != "nt" or not (sys.stdin.isatty() and sys.stdout.isatty()):
        return input(prompt).strip()
    import msvcrt
    print(prompt, end="", flush=True)
    char, text = msvcrt.getwch(), ""
    # Si ya hay más caracteres en espera es un texto pegado, no una tecla.
    if char in keys and not msvcrt.kbhit():
        print(char)
        return char
    while char not in "\r\n":
        if char == "\x03":
            raise KeyboardInterrupt
        if char == "\x1a":
            raise EOFError
        if char in "\x00\xe0" and msvcrt.kbhit():
            msvcrt.getwch()  # flechas y teclas de función
        elif char == "\b":
            if text:
                text = text[:-1]
                print("\b \b", end="", flush=True)
        elif char.isprintable():
            text += char
            print(char, end="", flush=True)
        char = msvcrt.getwch()
    print()
    return text.strip()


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
