"""Pantallas del portal: marco, avance de los archivos y lectura de teclas."""
import os
import sys
from contextlib import contextmanager
from pathlib import Path

from .. import frame
from ..exports.status import labelled


class Screen:
    def say(self, text="", color=frame.BORDER):
        print(frame.paint("  " + text if text else "", color), flush=True)

    def warn(self, text):
        self.say("\n  ! " + text + "\n", frame.ALERT)

    def box(self, title, lines):
        frame.show(title, lines)

    def clear(self):
        if frame.colored():
            print("\033[2J\033[H", end="", flush=True)

    def home(self, state, options):
        """Pantalla inicial: el archivo, su avance y las opciones."""
        lines = [line for entry in state["files"] for line in [*_progress(entry), ""]]
        if not lines:
            lines = ["! Añade un archivo XLSX o CSV en la carpeta files para empezar.", ""]
        for option in options:
            lines += [(f"[ {option.key} ]   {option.label}", frame.TITLE), ""]
        self.box("VARIANTS RESEARCH", [*lines, ("· Escribe ayuda para ver más, o salir para cerrar.", frame.SOFT)])

    def status(self, state, session):
        lines = []
        for entry in state["files"]:
            lines += [*_progress(entry), ""]
            counts = entry.get("status_counts", {})
            lines += [f"{labelled(status):<34}{count:>6}" for status, count in counts.items()
                      if status not in {"pending", "researching"}]
            lines.append("")
        lines += ["! " + warning for warning in state["warnings"]]
        self.box("ESTADO", [*lines, (f"· IA: {session}", frame.SOFT)])


def _progress(entry):
    name = (Path(entry["path"]).name, frame.TITLE)
    counts = entry.get("status_counts")
    if counts is None:
        unreadable = entry["capability"].startswith("Revisar archivo")
        return [name, "", "! No se pudo leer este archivo." if unreadable else "! Este formato no admite la investigación por lotes."]
    total = sum(counts.values())
    missing = counts.get("pending", 0) + counts.get("researching", 0)
    return [name, "", frame.bar(total - missing, total), "",
            f"Revisados  {total - missing:<12}Faltan  {missing}"]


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
def busy(title, label):
    """Marco con el tiempo transcurrido mientras responde Codex."""
    with frame.Board(title) as board:
        board.wait(label)
        yield board
