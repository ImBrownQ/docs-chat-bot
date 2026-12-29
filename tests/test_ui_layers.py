"""The layers of ui/: views → components → state; only services/ calls the backend."""
import ast
import unittest
from pathlib import Path

UI_FOLDER = Path(__file__).parent.parent / "ui"
BACKEND_PACKAGES = {"ingestion", "retrieval", "generation", "api", "conversations"}
TEXT_HELPERS = {"generation.citations"}                                       # formats text, calls nothing
FORBIDDEN_LAYERS = {
    "components": ("ui.views", "ui.app"),
    "services": ("ui.views", "ui.components", "ui.state", "ui.app"),
    "state": ("ui.views", "ui.components", "ui.services", "ui.app"),
}


def imports_of(path):
    """(module, name) of every import; name is empty for a plain "import module"."""
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            found += [(node.module, alias.name) for alias in node.names]
        elif isinstance(node, ast.Import):
            found += [(alias.name, "") for alias in node.names]
    return found


def calls_backend(module, name):
    if module.split(".")[0] not in BACKEND_PACKAGES or module in TEXT_HELPERS:
        return False
    return not name.isupper()                   # constants are fine


class UiLayersTest(unittest.TestCase):
    def test_only_services_call_the_backend(self):
        offenders = []
        for path in UI_FOLDER.rglob("*.py"):
            if path.parent.name == "services":
                continue
            for module, name in imports_of(path):
                if calls_backend(module, name):
                    offenders.append(f"{path.relative_to(UI_FOLDER)}: {module}.{name}")
        self.assertEqual(offenders, [])

    def test_no_layer_imports_the_one_above(self):
        offenders = []
        for layer, forbidden in FORBIDDEN_LAYERS.items():
            files = list((UI_FOLDER / layer).rglob("*.py"))
            self.assertTrue(files, layer)
            for path in files:
                for module, _name in imports_of(path):
                    if module.startswith(forbidden):
                        offenders.append(f"{path.relative_to(UI_FOLDER)}: {module}")
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
