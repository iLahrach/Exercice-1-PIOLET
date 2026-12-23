"""Command-line entry point for the on-demand source index."""

import argparse
import subprocess
import sys
from pathlib import Path, PurePosixPath

from .index import Inventory, Module, Symbol, scan


def bounded(maximum: int, minimum: int = 1):
    def convert(value: str) -> int:
        number = int(value)
        if not minimum <= number <= maximum:
            raise argparse.ArgumentTypeError(f"use a value from {minimum} to {maximum}")
        return number

    return convert


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description="Discover tracked PIOLET Python source without importing it.")
    commands = cli.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="show a fresh inventory, dependencies and metrics")
    search = commands.add_parser("search", help="find metadata by case-insensitive substring")
    search.add_argument("keyword")
    symbol = commands.add_parser("symbol", help="find an exact qualified name or dotted suffix")
    symbol.add_argument("name")
    symbol.add_argument("--source", action="store_true", help="include source after all matching metadata")
    symbol.add_argument("--max-lines", type=bounded(100), default=30, help="maximum source lines per match")
    outline = commands.add_parser("outline", help="show symbols and imports for a repo-relative Python path")
    outline.add_argument("path")
    for command in (build, search, symbol, outline):
        command.add_argument("--limit", type=bounded(100), default=12, help="maximum rows per result section")
        command.add_argument("--max-chars", type=bounded(20000, 128), default=6000, help="stdout character budget")
    return cli


def metadata(module: Module, symbol: Symbol) -> str:
    detail = f"  {symbol.signature}" if symbol.signature else ""
    return f"{module.path}:{symbol.start}-{symbol.end}  {symbol.kind} {symbol.name}{detail}"


def section(title: str, rows: list[str], limit: int) -> list[str]:
    rendered = [f"{title} ({len(rows)})", *rows[:limit]]
    if len(rows) > limit:
        rendered.append(f"... {len(rows) - limit} more")
    return rendered


def overview(inventory: Inventory, limit: int) -> list[str]:
    modules = inventory.modules
    names = inventory.names
    production = {module.name for module in modules if not module.is_test}
    imports = {module.name: {target for item in module.imports for target in item.targets(names)} for module in modules}
    external = sorted({
        item.base.partition(".")[0]
        for module in modules for item in module.imports if inventory.import_kind(item) == "external"
    })
    return [
        f"{inventory.tracked_count} tracked paths; {len(modules)} Python modules; "
        f"{sum(len(module.symbols) - 1 for module in modules)} declarations",
        *section("Unavailable Python paths", inventory.unavailable, limit),
        *section("Largest Python modules (physical lines)", [
            f"{len(module.lines):>5}  {module.path}" for module in
            sorted(modules, key=lambda module: (-len(module.lines), module.path))
        ], limit),
        *section("Most branch points (AST count)", [
            f"{module.branches:>5}  {module.path}" for module in
            sorted(modules, key=lambda module: (-module.branches, module.path))
        ], limit),
        *section("Resolved local imports", [
            f"{name} -> {', '.join(sorted(targets))}" for name, targets in imports.items() if targets
        ], limit),
        *section("External import roots", external, limit),
        *section("Probable test relationships (test -> imported module)", [
            f"{module.path} -> {', '.join(sorted(imports[module.name] & production)) or '(none found)'}"
            for module in modules if module.is_test
        ], limit),
    ]


def outline(inventory: Inventory, path: str, limit: int) -> list[str]:
    relative = PurePosixPath(path.replace("\\", "/")).as_posix()
    module = next((module for module in inventory.modules if module.path == relative), None)
    if module is None:
        return []
    return [
        metadata(module, module.symbols[0]),
        f"{len(module.lines)} physical lines; {module.branches} branch points",
        *section("Declarations", [metadata(module, symbol) for symbol in module.symbols[1:]], limit),
        *section("Imports", [
            f"{module.path}:{item.line}  [{inventory.import_kind(item)}] {item.statement}"
            for item in sorted(module.imports, key=lambda item: item.line)
        ], limit),
    ]


def matches(inventory: Inventory, args: argparse.Namespace) -> list[str]:
    symbols = [(module, symbol) for module in inventory.modules for symbol in module.symbols]
    if args.command == "search":
        keyword = args.keyword.casefold()
        found = [(module, symbol) for module, symbol in symbols if keyword in metadata(module, symbol).casefold()]
    else:
        found = [(module, symbol) for module, symbol in symbols if symbol.name == args.name]
        if not found:
            found = [(module, symbol) for module, symbol in symbols if symbol.name.endswith(f".{args.name}")]
    if not found:
        return []
    rows = section("Matches", [metadata(module, symbol) for module, symbol in found], args.limit)
    if args.command == "symbol" and args.source:
        for module, symbol in found[:args.limit]:
            first = max(symbol.start, 1)
            last = min(symbol.end, first + args.max_lines - 1)
            rows.append(f"Source {module.path}:{first}-{last}" if last else f"Source {module.path} (empty)")
            rows.extend(f"{line:>5} | {module.lines[line - 1]}" for line in range(first, last + 1))
            if last < symbol.end:
                rows.append(f"... {symbol.end - last} source lines omitted")
    return rows


def emit(rows: list[str], budget: int) -> None:
    output = "\n".join(rows) + "\n"
    if len(output) > budget:
        suffix = "\n... output truncated\n"
        output = output[:budget - len(suffix)] + suffix
    sys.stdout.write(output)


def main() -> int:
    cli = parser()
    args = cli.parse_args()
    if any(not value.strip() for value in (getattr(args, "keyword", "-"), getattr(args, "name", "-"))):
        cli.error("provide a nonempty search term or symbol name")
    sys.stdout.reconfigure(errors="backslashreplace")
    try:
        inventory = scan(Path.cwd())
    except (OSError, subprocess.CalledProcessError):
        print("Cannot enumerate Git-tracked paths. Run inside a Git worktree with Git available.", file=sys.stderr)
        return 2
    if args.command == "build":
        rows = overview(inventory, args.limit)
    elif args.command == "outline":
        rows = outline(inventory, args.path, args.limit)
    else:
        rows = matches(inventory, args)
    if not rows:
        print("No match in available tracked Python source. Run build to see unavailable paths.", file=sys.stderr)
        return 1
    emit(rows, args.max_chars)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
