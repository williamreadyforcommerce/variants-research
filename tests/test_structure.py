"""Las dependencias entre subpaquetes van en una sola dirección."""
import ast
import unittest

from variants_research.paths import PACKAGE

LAYERS = {"research": {"exports", "portal"}, "exports": {"portal"}, "portal": set()}
ENTRY_POINTS = {"main.py"}


def imported_subpackages(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.level:
            depth = len(path.relative_to(PACKAGE).parent.parts)
            if node.level == depth + 1:
                yield (node.module or "").split(".")[0]


class StructureTests(unittest.TestCase):
    def test_layers_do_not_depend_on_upper_layers(self):
        for path in PACKAGE.rglob("*.py"):
            parts = path.relative_to(PACKAGE).parts
            if parts[0] in ENTRY_POINTS:
                continue
            forbidden = LAYERS[parts[0]] if len(parts) > 1 else set(LAYERS)
            with self.subTest(module="/".join(parts)):
                self.assertFalse(forbidden & set(imported_subpackages(path)))


if __name__ == "__main__":
    unittest.main()
