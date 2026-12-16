"""Marcos de la terminal, comunes al portal y al motor: una sola forma de mostrar las cosas."""
import logging
import os
import shutil
import sys
import textwrap
import threading
import time
from functools import cache

BORDER, TITLE, TEXT, SOFT, GOOD, ALERT = "36", "1;97", "97", "90", "32", "33"
MARKS = {"✓": GOOD, "=": TEXT, "–": SOFT, "!": ALERT, "↻": ALERT, "·": SOFT, "█": BORDER, "░": BORDER}


@cache
def colored():
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.environ.get("TERM") == "dumb":
        return False
    if os.name == "nt":
        import ctypes
        handle, mode = ctypes.windll.kernel32.GetStdHandle(-11), ctypes.c_ulong()
        if ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            ctypes.windll.kernel32.SetConsoleMode(handle, mode.value | 4)
    return True


def paint(text, color):
    return f"\033[{color}m{text}\033[0m" if colored() else text


def inner():
    """Ancho útil: cómodo de leer y siempre dentro de la ventana."""
    return max(34, min(64, shutil.get_terminal_size((80, 24)).columns - 11))


def short(text, size=None):
    size = size or inner()
    return text if len(text) <= size else text[:size - 1] + "…"


def _color(text):
    start = text.strip()
    if not start:
        return TEXT
    if start == start.upper() and any(char.isalpha() for char in start) and not text.startswith(" "):
        return TITLE
    return MARKS.get(start[0], TEXT)


def rows(text="", color=None):
    """Una línea de contenido como una o más filas con sus dos bordes."""
    margin = " " * (len(text) - len(text.lstrip()))
    parts = textwrap.wrap(text, inner(), subsequent_indent=margin) or [""]
    side, color = paint("│", BORDER), color or _color(text)
    return [f"  {side}   {paint(part.ljust(inner()), color)}   {side}" for part in parts]


def top(title):
    title = short(title, inner())
    return "  " + paint("╭─ ", BORDER) + paint(title, TITLE) + paint(" " + "─" * (inner() + 3 - len(title)) + "╮", BORDER)


def bottom():
    return "  " + paint("╰" + "─" * (inner() + 6) + "╯", BORDER)


def box(title, lines):
    """Marco completo. Cada línea es un texto o una pareja (texto, color)."""
    body = [row for line in ["", *lines, ""] for row in (rows(*line) if isinstance(line, tuple) else rows(line))]
    return [top(title), *body, bottom()]


def show(title, lines):
    print("\n" + "\n".join(box(title, lines)) + "\n", flush=True)


def bar(done, total, size=34):
    """Barra con porcentaje; solo marca 100 % cuando no falta nada."""
    share = done / total if total else 0
    percent = 100 if share >= 1 else max(1, min(99, round(share * 100))) if done else 0
    full = round(size * percent / 100)
    return "█" * full + "░" * (size - full) + f"   {percent} %"


class Board:
    """Marco abierto: recibe resultados y, mientras espera, mantiene viva su última línea."""

    current = None

    def __init__(self, title):
        self.title, self.label, self.since = title, "", time.monotonic()
        self.lock, self.stop, self.thread = threading.RLock(), threading.Event(), None

    def __enter__(self):
        print("\n" + top(self.title), *rows(), sep="\n", flush=True)
        Board.current = self
        if colored():
            self.thread = threading.Thread(target=self._pulse, daemon=True)
            self.thread.start()
        return self

    def __exit__(self, *_error):
        self.stop.set()
        if self.thread:
            self.thread.join()
        Board.current = None
        self._clear()
        print(*rows(), bottom(), "", sep="\n", flush=True)

    def say(self, text="", color=None):
        with self.lock:
            self._clear()
            print(*rows(text, color), sep="\n", flush=True)

    def wait(self, label):
        """Texto de la línea viva, con el tiempo que lleva."""
        with self.lock:
            self.label, self.since = label, time.monotonic()

    def _clear(self):
        if colored():
            print("\r\033[K", end="", flush=True)

    def _pulse(self):
        step = 0
        while not self.stop.wait(0.25):
            with self.lock:
                step += 1
                minutes, seconds = divmod(int(time.monotonic() - self.since), 60)
                elapsed = f"{minutes} min {seconds} s" if minutes else f"{seconds} s"
                text = short(f"{'⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'[step % 10]} {self.label} · {elapsed}")
                print("\r" + rows(text, SOFT)[0], end="", flush=True)


class Notices(logging.Handler):
    """Avisos del motor dentro del marco abierto, o en una línea propia si no hay ninguno."""

    def emit(self, record):
        text = "! " + record.getMessage()
        if Board.current:
            Board.current.say(text)
        else:
            print("\n  " + text, file=sys.stderr, flush=True)
