"""Bloqueos de proceso liberados por el SO, incluso después de una interrupción."""
import os
from contextlib import ExitStack, contextmanager
from pathlib import Path

from .paths import portal_dir


@contextmanager
def file_lock(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError("Ya hay un portal o mantenimiento activo para este proyecto.") from error
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


@contextmanager
def portal_lock(root):
    runs = Path(root) / "runs"
    legacy = runs / "portal/session.lock"
    with ExitStack() as stack:
        # Compatibilidad durante la migración: respetar también una instancia anterior.
        if legacy.is_file():
            stack.enter_context(file_lock(legacy))
        stack.enter_context(file_lock(portal_dir(runs) / "session.lock"))
        yield
