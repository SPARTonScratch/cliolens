"""Command-line interface for ClioLens."""

from __future__ import annotations

import argparse
import contextlib
import os
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import NoReturn

from . import __version__
from .formatter import MarkdownFormatter
from .scanner import ProjectScanner
from .utils import estimate_tokens, format_count, format_size, parse_size, style

PROG = "cliolens"
DEFAULT_OUTPUT = "cliolens project context.md"
STDOUT_TOKEN = "-"

NOTES = """\
Notes:
  - Built-in exclusions always apply. They include lockfiles such as
    package-lock.json, uv.lock, and poetry.lock, and secret files such as
    .env, .envrc, *.pem, and *.key.
  - "Scanned" means files encountered outside pruned directories.

"""


EXAMPLES = """\
examples:
  cliolens .                                  dump to Downloads/cliolens/
  cliolens . -o -                             print the dump to stdout instead
  cliolens . -o context.md                    dump to a specific file
  cliolens C:\\Dev\\app -o dump.md -e "*.test.js" -e "docs/"
  cliolens . --dry-run                        preview what would be included/skipped
  cliolens . -o out.md -m 50KB --no-gitignore truncate at 50KB, ignore .gitignore
  cliolens . -o out.md -t 128000              warn if the dump exceeds 128K tokens
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description=(
            "Pack a project directory into one Markdown file with a directory "
            "tree, file contents, and token estimates."
        ),
        epilog=EXAMPLES + NOTES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "directory",
        nargs="?",
        default=".",
        metavar="DIRECTORY",
        help="root directory to scan (default: current directory)",
    )
    parser.add_argument(
        "-o", "--output", metavar="PATH",
        help="output file or directory; '-o -' prints to stdout",
    )
    parser.add_argument(
        "--here", action="store_true",
        help="write a generated filename in the current directory",
    )
    parser.add_argument(
        "--output-dir", metavar="DIR", help="directory for the generated filename"
    )
    parser.add_argument(
        "--no-timestamp", action="store_true",
        help="overwrite a stable generated filename",
    )
    parser.add_argument(
        "--include-secrets", action="store_true",
        help="include secret files that built-in rules would exclude",
    )
    parser.add_argument(
        "-m", "--max-file-size", default="100KB", metavar="SIZE",
        help="max file size included in full; larger files are truncated with a notice "
             "(supports B/KB/MB/GB, default: 100KB)",
    )
    parser.add_argument(
        "-e", "--exclude", action="append", default=[], metavar="GLOB",
        help="additional glob pattern to exclude, e.g. '*.log' or 'temp/' (repeatable)",
    )
    parser.add_argument(
        "-n", "--no-gitignore", action="store_true",
        help="ignore the project's .gitignore files (built-in exclusions still apply)",
    )
    parser.add_argument(
        "-f", "--follow-symlinks", action="store_true",
        help="follow symbolic links during traversal (loop-safe)",
    )
    parser.add_argument(
        "-d", "--dry-run", action="store_true",
        help="report what would be included/skipped without generating output",
    )
    parser.add_argument(
        "-t", "--max-tokens", type=int, default=0, metavar="N",
        help="warn if the estimated token count exceeds N (0 = no limit)",
    )
    parser.add_argument(
        "--show-binary", action="store_true",
        help="include binary files as base64 text instead of placeholders",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}",
    )
    return parser


def _fail(message: str) -> NoReturn:
    print(f"{style('error:', 'red', 'bold')} {message}", file=sys.stderr)
    raise SystemExit(1)


def _warn(message: str) -> None:
    print(f"{style('warning:', 'yellow', 'bold')} {message}", file=sys.stderr)


def _write_stdout(document: str) -> None:
    try:
        with contextlib.suppress(AttributeError, OSError, ValueError):
            sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
        sys.stdout.write(document)
        sys.stdout.flush()
    except UnicodeEncodeError:
        # Console encoding can't take UTF-8
        sys.stdout.buffer.write(document.encode("utf-8", errors="replace"))
        sys.stdout.buffer.flush()
    except BrokenPipeError:
        # Downstream consumer (for example `| more`) closed the pipe. Exit quietly.
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        raise SystemExit(1) from None


def _print_dry_run(result, *, show_binary: bool = False, output_path: Path | None = None) -> None:
    print(
        f"{style('[dry run]', 'cyan', 'bold')} {style('cliolens v' + __version__, 'cyan')}"
        ": no output generated\n"
    )
    print(f"root: {result.root}\n")
    print(f"output: {output_path.resolve() if output_path is not None else '<stdout>'}\n")
    print(
        style(
            f"would include ({format_count(result.files_included)} files):",
            "green", "bold",
        )
    )
    for entry in result.entries:
        tags = []
        if entry.is_binary:
            tags.append("binary, base64 content" if show_binary else "binary, placeholder")
        if entry.truncated:
            tags.append("truncated")
        suffix = f"  [{', '.join(tags)}]" if tags else ""
        print(f"  {entry.relative_path}  ({format_size(entry.size_bytes)}){suffix}")
    print()
    skipped_files = [s for s in result.skipped if not s.relative_path.endswith("/")]
    skipped_dirs = [s for s in result.skipped if s.relative_path.endswith("/")]
    print(style(f"would skip files ({format_count(len(skipped_files))}):", "yellow", "bold"))
    for skip in skipped_files:
        print(f"  {skip.relative_path}  ({skip.reason})")
    print()
    print(style(f"would prune directories ({format_count(len(skipped_dirs))}):", "yellow", "bold"))
    for skip in skipped_dirs:
        print(f"  {skip.relative_path}  ({skip.reason})")
    print()
    print(
        f"summary: {format_count(result.files_scanned)} scanned, "
        f"{format_count(result.files_included)} included, "
        f"{format_count(result.files_skipped)} skipped, "
        f"{format_count(result.directories_pruned)} directories pruned"
    )


def _print_summary(result, args, output_path: Path | None, document: str) -> None:
    tokens = estimate_tokens(document)
    resolved = output_path.resolve() if output_path is not None else None
    print(
        "\n".join(
            [
                f"{style('cliolens v' + __version__, 'cyan', 'bold')}"
                f"{style(': context dump complete', 'dim')}",
                f"  root      {result.root}",
                f"  scanned   {format_count(result.files_scanned)} files",
                f"  included  {format_count(result.files_included)} files",
                f"  skipped   {format_count(result.files_skipped)} files",
                f"  pruned    {format_count(result.directories_pruned)} directories",
                f"  output    {resolved if resolved is not None else '<stdout>'}",
            ]
        ),
        file=sys.stderr,
    )
    contributors = [e for e in result.entries if e.content]
    if contributors:
        print("  largest content contributors:", file=sys.stderr)
        for entry in sorted(contributors, key=lambda e: len(e.content or ""), reverse=True)[:5]:
            entry_tokens = estimate_tokens(entry.content or "")
            print(
                f"    {entry.relative_path}  ({format_size(entry.size_bytes)}, "
                f"~{format_count(entry_tokens)} tokens)",
                file=sys.stderr,
            )

    if args.max_tokens > 0 and tokens > args.max_tokens:
        print(
            style(
                f"WARNING: Estimated tokens ({format_count(tokens)}) exceed --max-tokens "
                f"limit ({format_count(args.max_tokens)}).\n"
                "The model may truncate or reject this context. Consider:\n"
                "  - Reducing --max-file-size\n"
                "  - Adding --exclude patterns\n"
                "  - Splitting the project into multiple dumps",
                "yellow",
            ),
            file=sys.stderr,
        )


def _downloads() -> Path:
    if os.name == "nt":
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "{374DE290-123F-4565-9164-39C4925E467B}")
        return Path(os.path.expandvars(winreg.ExpandEnvironmentStrings(value)))
    return Path.home() / "Downloads"


def _slug(root: Path) -> str:
    text = unicodedata.normalize("NFKD", root.resolve().name.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", "-", text, flags=re.UNICODE).strip("-")[:80].rstrip("-") or "project"


def _available(path: Path) -> Path:
    candidate = path
    index = 2
    while os.path.lexists(candidate):
        candidate = path.with_name(f"{path.stem}-{index}{path.suffix}")
        index += 1
    return candidate


def _output(args, root: Path) -> tuple[Path | None, bool]:
    if args.output == STDOUT_TOKEN:
        return None, False
    if args.output:
        path = Path(args.output).expanduser()
        if not (path.is_dir() or args.output.endswith(("/", "\\"))):
            return path, False
        directory = path
    elif args.here:
        directory = Path.cwd()
    elif args.output_dir:
        directory = Path(args.output_dir).expanduser()
    elif os.environ.get("CLIOLENS_OUTPUT_DIR"):
        directory = Path(os.environ["CLIOLENS_OUTPUT_DIR"]).expanduser()
    else:
        directory = _downloads() / "cliolens"
        if not directory.is_absolute():
            _fail(
                f"Default output directory '{directory}' is not absolute; "
                "use --output-dir or -o."
            )
    suffix = "" if args.no_timestamp else datetime.now().strftime("-%Y%m%d-%H%M%S")
    path = directory / f"{_slug(root)}-context{suffix}.md"
    return (path if args.no_timestamp else _available(path)), not args.no_timestamp


def _run(argv: list[str] | None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # Validate inputs.
    root = Path(args.directory)
    if not root.exists():
        _fail(f"Directory '{root}' does not exist.")
    if root.is_file():
        _fail(f"'{root}' is a file, not a directory.")
    if not root.is_dir():
        _fail(f"'{root}' is not a directory.")
    try:
        with os.scandir(root):
            pass
    except PermissionError:
        _fail(f"Permission denied reading '{root}'.")
    except OSError as exc:
        _fail(f"Could not read '{root}': {exc}")

    try:
        max_size = parse_size(args.max_file_size)
    except ValueError as exc:
        parser.error(str(exc))  # exits with code 2 (usage error)
    if max_size <= 0:
        parser.error("--max-file-size must be greater than 0")

    if args.max_tokens < 0:
        parser.error("--max-tokens must be >= 0")

    if args.output is not None and not args.output.strip():
        parser.error("-o/--output must not be empty")
    if args.output_dir is not None and not args.output_dir.strip():
        parser.error("--output-dir must not be empty")

    try:
        output_path, exclusive = _output(args, root)
    except OSError as exc:
        _fail(f"Could not resolve output directory: {exc}")

    # Scan.
    scanner = ProjectScanner(
        root,
        max_file_size=max_size,
        use_gitignore=not args.no_gitignore,
        user_excludes=args.exclude,
        follow_symlinks=args.follow_symlinks,
        show_binary=args.show_binary,
        include_secrets=args.include_secrets,
        protect_paths={output_path} if output_path is not None else None,
        warn=_warn,
    )
    result = scanner.scan()

    if args.dry_run:
        _print_dry_run(result, show_binary=args.show_binary, output_path=output_path)
        return 0

    # Format and write.
    document = MarkdownFormatter(
        max_file_size_label=args.max_file_size,
    ).format(result)

    if output_path is not None:
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            if exclusive:
                base = output_path
                while True:
                    try:
                        with output_path.open("x", encoding="utf-8") as fh:
                            fh.write(document)
                        break
                    except FileExistsError:
                        output_path = _available(base)
            else:
                output_path.write_text(document, encoding="utf-8")
        except PermissionError:
            _fail(f"Permission denied writing '{output_path}'.")
        except OSError as exc:
            _fail(f"Could not write '{output_path}': {exc}")
    else:
        _write_stdout(document)

    _print_summary(result, args, output_path, document)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Entry point (registered as the ``cliolens`` console script)."""
    try:
        return _run(argv)
    except KeyboardInterrupt:
        print(style("\ninterrupted.", "red"), file=sys.stderr)
        return 130
