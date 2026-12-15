"""Lectura y escritura JSON compartidas; las escrituras son atómicas."""
import json
import os
import tempfile
from pathlib import Path

_REQUIRED = object()


def read_json(path, default=_REQUIRED):
    """Lee JSON UTF-8. Con `default`, un archivo ausente no es un error."""
    path = Path(path)
    if default is not _REQUIRED and not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_json(path, value):
    """Sustituye el archivo completo o lo deja intacto; nunca escribe a medias."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
