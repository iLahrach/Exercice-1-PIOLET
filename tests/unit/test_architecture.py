"""Check the static dependency direction of the installed source packages."""

import ast
import unittest
from graphlib import CycleError, TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "src"
DOMAIN = "piolet.domain"
APPLICATION = "piolet.application"
DELIVERY_AND_ADAPTERS = (
    "dotenv",
    "fastapi",
    "google",
    "httpx",
    "psycopg",
    "requests",
    "sqlite3",
    "starlette",
    "uvicorn",
)


def within(module: str, package: str) -> bool:
    return module == package or module.startswith(package + ".")


def imports(path: Path, package: str, modules: dict[str, Path]) -> list[tuple[int, str]]:
    targets = []
    for node in ast.walk(ast.parse(path.read_bytes(), filename=str(path))):
        if isinstance(node, ast.Import):
            targets.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""), package)
            for alias in node.names:
                candidate = f"{base}.{alias.name}"
                targets.append((node.lineno, candidate if candidate in modules else base))
    return sorted(set(targets))


class ArchitectureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.modules = {}
        for path in sorted(SOURCE.rglob("*.py")):
            parts = path.relative_to(SOURCE).with_suffix("").parts
            module = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
            cls.modules[module] = path
        if not cls.modules:
            raise AssertionError(f"No source modules found in {SOURCE}")

        cls.dependencies = {
            module: imports(
                path,
                module if path.name == "__init__.py" else module.rpartition(".")[0],
                cls.modules,
            )
            for module, path in cls.modules.items()
        }

    def test_dependencies_point_inward(self) -> None:
        production_roots = {module.partition(".")[0] for module in self.modules}
        violations = []
        for module, dependencies in self.dependencies.items():
            if within(module, DOMAIN):
                allowed = (DOMAIN,)
            elif within(module, APPLICATION):
                allowed = (DOMAIN, APPLICATION)
            else:
                allowed = None

            for line, target in dependencies:
                production = target.partition(".")[0] in production_roots
                external_adapter = any(within(target, root) for root in DELIVERY_AND_ADAPTERS)
                if within(target, "tests") or (
                    allowed is not None
                    and (production or external_adapter)
                    and not any(within(target, root) for root in allowed)
                ):
                    path = self.modules[module].relative_to(SOURCE.parent).as_posix()
                    violations.append(f"{path}:{line} {module} imports {target}")
        self.assertFalse(violations, "\n" + "\n".join(violations))

    def test_static_imports_are_acyclic(self) -> None:
        graph = TopologicalSorter(
            {
                module: {target for _, target in dependencies if target in self.modules}
                for module, dependencies in self.dependencies.items()
            }
        )
        try:
            graph.prepare()
        except CycleError as exc:
            self.fail("Import cycle: " + " -> ".join(exc.args[1]))
