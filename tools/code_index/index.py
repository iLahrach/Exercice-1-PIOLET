"""Collect static Python metadata without importing the application."""

import ast
import io
import subprocess
import sys
import tokenize
from bisect import bisect_right
from dataclasses import dataclass, field
from importlib.util import resolve_name
from pathlib import Path, PurePosixPath


EXCLUDED_WORDS = {
    "backup", "backups", "cache", "caches", "config", "configs", "credential",
    "credentials", "data", "dist", "dump", "dumps", "fixtures", "generated", "logs",
    "private", "records", "secret", "secrets", "settings", "token", "tokens", "vendor",
}
BRANCH_NODES = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.match_case)


def git(cwd: Path, *args: str) -> bytes:
    result = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, check=True)
    return result.stdout


def eligible(path: PurePosixPath) -> bool:
    if path.suffix != ".py" or path.is_absolute():
        return False
    for part in path.parts:
        if part.startswith(".") or part.casefold() in {"build", "__pycache__"}:
            return False
        words = part.casefold().replace("-", ".").replace("_", ".").split(".")
        if EXCLUDED_WORDS.intersection(words):
            return False
    return True


def source_path(root: Path, path: PurePosixPath) -> Path:
    current = root
    for part in path.parts:
        current = current / part
        if current.is_symlink() or current.is_junction():
            raise ValueError("linked path")
    if not current.is_file():
        raise ValueError("missing or not a regular file")
    return current


@dataclass(frozen=True)
class Symbol:
    name: str
    kind: str
    signature: str
    start: int
    end: int


@dataclass(frozen=True)
class Import:
    line: int
    statement: str
    base: str
    members: tuple[str, ...] = ()

    def targets(self, modules: set[str]) -> set[str]:
        children = {f"{self.base}.{name}" for name in self.members} & modules
        if children:
            if self.base in modules and any(f"{self.base}.{name}" not in children for name in self.members):
                children.add(self.base)
            return children
        return {self.base} & modules


@dataclass
class Module:
    path: str
    name: str
    lines: list[str]
    branches: int
    is_test: bool
    symbols: list[Symbol] = field(default_factory=list)
    imports: list[Import] = field(default_factory=list)


class Collect(ast.NodeVisitor):
    def __init__(self, module: Module, package: str, decorator_lines: list[int]):
        self.module = module
        self.package = package
        self.decorator_lines = decorator_lines
        self.prefix = module.name
        self.parent_kind = "module"

    def definition(self, node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef, kind: str, signature: str) -> None:
        name = f"{self.prefix}.{node.name}"
        start = node.lineno
        if node.decorator_list:
            pos = bisect_right(self.decorator_lines, node.decorator_list[0].lineno)
            start = self.decorator_lines[pos - 1]
        self.module.symbols.append(Symbol(name, kind, signature, start, node.end_lineno))
        previous = self.prefix, self.parent_kind
        self.prefix = name if kind == "class" else f"{name}.<locals>"
        self.parent_kind = kind
        self.generic_visit(node)
        self.prefix, self.parent_kind = previous

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        bases = ", ".join(ast.unparse(item) for item in [*node.bases, *node.keywords])
        parameters = type_parameters(node)
        signature = f"{node.name}{parameters}({bases})" if bases else f"{node.name}{parameters}"
        self.definition(node, "class", signature)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        kind = "method" if self.parent_kind == "class" else "function"
        signature = f"{node.name}{type_parameters(node)}({ast.unparse(node.args)})"
        if node.returns is not None:
            signature += f" -> {ast.unparse(node.returns)}"
        if isinstance(node, ast.AsyncFunctionDef):
            kind = f"async {kind}"
        self.definition(node, kind, signature)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.module.imports.append(Import(node.lineno, f"import {ast.unparse(alias)}", alias.name))

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        base = node.module or ""
        if node.level:
            try:
                base = resolve_name("." * node.level + base, self.package)
            except ImportError:
                base = ""
        self.module.imports.append(Import(
            node.lineno, ast.unparse(node), base, tuple(alias.name for alias in node.names),
        ))


def type_parameters(node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    params = getattr(node, "type_params", ())
    return f"[{', '.join(map(ast.unparse, params))}]" if params else ""


def decorator_starts(source: str) -> list[int]:
    starts = []
    at_statement_start = True
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.NEWLINE:
            at_statement_start = True
        elif token.type not in {tokenize.INDENT, tokenize.DEDENT, tokenize.NL, tokenize.COMMENT}:
            if at_statement_start and token.string == "@":
                starts.append(token.start[0])
            at_statement_start = False
    return starts


def parse(path: PurePosixPath, source: str) -> Module:
    tree = ast.parse(source)
    parts = path.with_suffix("").parts
    if parts[0] == "src" and len(parts) > 1:
        parts = parts[1:]
    name = ".".join(parts[:-1] if path.name == "__init__.py" and len(parts) > 1 else parts)
    package = name if path.name == "__init__.py" else name.rpartition(".")[0]
    lines = source.split("\n")
    if lines[-1] == "":
        lines.pop()
    nodes = list(ast.walk(tree))
    branches = sum(isinstance(node, BRANCH_NODES) for node in nodes)
    is_test = path.stem.startswith("test_") or path.stem.endswith("_test") or any(
        isinstance(node, ast.ClassDef)
        and any(ast.unparse(base).rsplit(".", 1)[-1] == "TestCase" for base in node.bases)
        for node in nodes
    )
    module = Module(path.as_posix(), name, lines, branches, is_test)
    module.symbols.append(Symbol(name, "module", "", 1 if lines else 0, len(lines)))
    Collect(module, package, decorator_starts(source)).visit(tree)
    return module


@dataclass
class Inventory:
    tracked_count: int
    modules: list[Module]
    unavailable: list[str]

    @property
    def names(self) -> set[str]:
        return {module.name for module in self.modules}

    def import_kind(self, item: Import) -> str:
        if item.targets(self.names):
            return "local"
        root = item.base.partition(".")[0]
        if not root or root in {name.partition(".")[0] for name in self.names}:
            return "unresolved"
        return "stdlib" if root in sys.stdlib_module_names else "external"


def scan(cwd: Path) -> Inventory:
    root = Path(git(cwd, "rev-parse", "--show-toplevel").decode("utf-8").rstrip("\r\n"))
    entries = git(root, "ls-files", "--cached", "--stage", "-z").split(b"\0")
    tracked = {}
    for entry in filter(None, entries):
        metadata, path = entry.split(b"\t", 1)
        mode, _, stage = metadata.split()
        tracked[path] = stage == b"0" and mode in {b"100644", b"100755"}
    ignored = set(git(root, "ls-files", "--cached", "--ignored", "--exclude-standard", "-z").split(b"\0"))
    inventory = Inventory(len(tracked), [], [])
    for raw_path, regular in tracked.items():
        path = PurePosixPath(raw_path.decode("utf-8", errors="surrogateescape"))
        if not regular or raw_path in ignored or not eligible(path):
            continue
        try:
            with tokenize.open(source_path(root, path)) as stream:
                source = stream.read()
            inventory.modules.append(parse(path, source))
        except (OSError, ValueError, SyntaxError, tokenize.TokenError) as error:
            reason = f"line {error.lineno}" if isinstance(error, SyntaxError) and error.lineno else ""
            inventory.unavailable.append(f"{path} ({type(error).__name__}{' ' + reason if reason else ''})")
    return inventory
