"""Consecutivos APL deterministas; nunca generan ni sustituyen una base aleatoria."""
import re

BASE = re.compile(r"APL[0-9]{6}")
VARIANT = re.compile(r"(APL[0-9]{6})(-V|-)([0-9]+)")


class VariantSKUs:
    """Reserva también los SKU históricos para no reutilizarlos durante un traslado."""

    def __init__(self, rows):
        self.used = {row["SKU"] for row in rows if row["SKU"]}

    def sequence(self, rows, *, converted=False):
        if converted:
            base = rows[0]["SKU"]
            if not BASE.fullmatch(base):
                raise ValueError("El single requiere un SKU APL seguido de seis dígitos para crear variantes")
            return base, "-V", 0
        matches = [VARIANT.fullmatch(row["SKU"]) for row in rows]
        if not matches or not all(matches):
            raise ValueError("No se puede determinar el formato APL de las variantes existentes")
        formats = {(match[1], match[2]) for match in matches}
        if len(formats) != 1:
            raise ValueError("Las variantes tienen bases o formatos SKU distintos; requiere revisión")
        base, separator = formats.pop()
        return base, separator, max(int(match[3]) for match in matches)

    def allocate(self, sequence, count):
        base, separator, number = sequence
        result = []
        while len(result) < count:
            number += 1
            sku = f"{base}{separator}{number}"
            if sku not in self.used:
                self.used.add(sku)
                result.append(sku)
        return result


def converted_sku(before, after):
    """Única sustitución de SKU permitida en los datos core del single convertido."""
    match = VARIANT.fullmatch(after)
    return bool(BASE.fullmatch(before) and match and match[1] == before and match[2] == "-V")


def same_pattern(skus):
    """Todos comparten base APL y separador."""
    matches = [VARIANT.fullmatch(sku) for sku in skus]
    return all(matches) and len({(match[1], match[2]) for match in matches}) == 1
