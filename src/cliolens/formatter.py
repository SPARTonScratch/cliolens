"""Render the directory tree and assemble the Markdown document."""

from __future__ import annotations

from datetime import datetime

from . import __version__
from .scanner import TRUNCATED_LINE_COUNT, FileEntry, ScanResult
from .utils import estimate_tokens, format_count, format_size

LANGUAGE_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".jsx": "jsx",
    ".vue": "vue",
    ".svelte": "svelte",
    ".cs": "csharp",
    ".kt": "kotlin",
    ".swift": "swift",
    ".md": "markdown",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".html": "html",
    ".css": "css",
    ".sh": "bash",
    ".bash": "bash",
    ".ps1": "powershell",
    ".bat": "batch",
    ".cmd": "batch",
    ".rs": "rust",
    ".go": "go",
    ".java": "java",
    ".c": "c",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".cc": "cpp",
    ".h": "cpp",
    ".hpp": "cpp",
    ".rb": "ruby",
    ".php": "php",
    ".sql": "sql",
    ".toml": "toml",
    ".ini": "ini",
    ".cfg": "ini",
    ".xml": "xml",
}

# Comment marker used for truncation notices inside code fences.
_COMMENT_MARKERS = {
    "python": "#", "bash": "#", "yaml": "#", "toml": "#", "ini": "#",
    "sql": "--",
}
_DEFAULT_MARKER = "//"


def language_for(relative_path: str) -> str:
    """Infer a Markdown fence language from the file extension."""
    name = relative_path.rsplit("/", 1)[-1].lower()
    if name in {"dockerfile", "makefile"}:
        return {"dockerfile": "dockerfile", "makefile": "makefile"}[name]
    dot = name.rfind(".")
    if dot <= 0:  # no extension, or dotfiles like '.gitignore'
        return ""
    return LANGUAGE_MAP.get(name[dot:], "")


def fence_for(content: str) -> str:
    """The shortest code fence that safely wraps *content*.

    CommonMark: a fence of N backticks is closed only by N-or-more
    backticks, so (longest run in the content + 1) is always safe and using
    ``max(3, ...)`` keeps ordinary files at conventional triple backticks.
    """
    longest = run = 0
    for ch in content:
        run = run + 1 if ch == "`" else 0
        if run > longest:
            longest = run
    return "`" * max(3, longest + 1)


class _Node:
    __slots__ = ("dirs", "files")

    def __init__(self) -> None:
        self.dirs: dict[str, _Node] = {}
        self.files: list[str] = []


class TreeRenderer:
    """Tree with box-drawing characters."""

    def render(self, root_name: str, directories: list[str], files: list[str]) -> str:
        root = _Node()
        for dir_path in directories:
            node = root
            for part in dir_path.split("/"):
                node = node.dirs.setdefault(part, _Node())
        for file_path in files:
            parts = file_path.split("/")
            node = root
            for part in parts[:-1]:
                node = node.dirs.setdefault(part, _Node())
            node.files.append(parts[-1])

        lines = [f"{root_name}/"]
        self._render(root, "", lines)
        return "\n".join(lines)

    def _render(self, node: _Node, prefix: str, lines: list[str]) -> None:
        items: list[tuple[str, bool]] = (
            [(name, True) for name in sorted(node.dirs, key=str.casefold)]
            + [(name, False) for name in sorted(node.files, key=str.casefold)]
        )
        for index, (name, is_dir) in enumerate(items):
            last = index == len(items) - 1
            connector = "└── " if last else "├── "
            lines.append(f"{prefix}{connector}{name}{'/' if is_dir else ''}")
            if is_dir:
                extension = "    " if last else "│   "
                self._render(node.dirs[name], prefix + extension, lines)


class MarkdownFormatter:
    """Assembles the single-file context dump."""

    def __init__(self, *, max_file_size_label: str) -> None:
        self._size_label = max_file_size_label

    def format(self, result: ScanResult) -> str:
        body = self._render_body(result)
        # The header reports the final document's own size, so iterate until
        # the reported tokens and characters match the final document exactly.
        tokens = chars = 0
        for _ in range(20):
            doc = self._render_header(result, tokens, chars) + body
            new_tokens = estimate_tokens(doc)
            new_chars = len(doc)
            if new_tokens == tokens and new_chars == chars:
                return doc
            tokens, chars = new_tokens, new_chars
        return self._render_header(result, tokens, chars) + body

    def _render_header(self, result: ScanResult, tokens: int, chars: int) -> str:
        dt = datetime.now().astimezone()
        offset = dt.strftime("%z")          # "-0400"
        now = dt.strftime("%Y-%m-%d %H:%M:%S ") + offset[:3] + ":" + offset[3:]
        root_name = result.root.name or str(result.root)
        return (
            "# Project Context Dump\n"
            "\n"
            "## Metadata\n"
            f"- **Project Name:** {root_name}\n"
            f"- **Root Path:** {result.root}\n"
            f"- **Generated At:** {now}\n"
            f"- **Files Scanned:** {format_count(result.files_scanned)}\n"
            f"- **Files Included:** {format_count(result.files_included)}\n"
            f"- **Files Skipped:** {format_count(result.files_skipped)}\n"
            f"- **Directories Pruned:** {format_count(result.directories_pruned)}\n"
            f"- **Estimated Tokens:** {format_count(tokens)} (~{format_count(chars)} characters)\n"
            f"- **Total Source Size:** {format_size(result.total_bytes)}\n"
            "\n"
            "---\n"
            "\n"
        )

    def _render_body(self, result: ScanResult) -> str:
        root_name = result.root.name or str(result.root)
        tree = TreeRenderer().render(
            root_name, result.directories, [e.relative_path for e in result.entries]
        )
        tree_fence = fence_for(tree)
        parts = [
            f"## Directory Tree\n\n{tree_fence}\n{tree}\n{tree_fence}\n\n---\n\n## File Contents\n",
        ]
        for entry in result.entries:
            rendered = self._render_entry(entry)
            if rendered:
                parts.append(rendered)
        parts.append(f"End of dump. Generated by cliolens v{__version__}\n")
        return "\n".join(parts)

    def _render_entry(self, entry: FileEntry) -> str:
        header = f"### {entry.relative_path}\n"

        if entry.is_binary:
            if entry.content is None:
                # Placeholder; content not dumped (default)
                return (
                    f"{header}\n"
                    f"[Binary file: {entry.mime_type}, {format_size(entry.size_bytes)}"
                    "; content omitted]\n"
                )
            # Base64 content dumped (--show-binary)
            fence = fence_for(entry.content)
            if entry.truncated:
                shown = format_size(entry.size_bytes - entry.omitted_bytes)
                notice = (
                    f"// [Binary content truncated: file is {format_size(entry.size_bytes)}, "
                    f"max allowed is {self._size_label}]\n"
                    f"// First {shown} of binary data shown as base64 below:\n"
                )
                tail = f"\n// [... {format_size(entry.omitted_bytes)} of binary data omitted ...]"
                return f"{header}\n{fence}\n{notice}{entry.content}{tail}\n{fence}\n"
            return f"{header}\n{fence}\n{entry.content}\n{fence}\n"

        lang = language_for(entry.relative_path)
        body = entry.content or ""
        fence = fence_for(body)
        open_fence = f"{fence}{lang}" if lang else fence

        if entry.truncated:
            marker = _COMMENT_MARKERS.get(lang, _DEFAULT_MARKER)
            notice = (
                f"{marker} [Content truncated: file is {format_size(entry.size_bytes)}, "
                f"max allowed is {self._size_label}]\n"
                f"{marker} Up to {TRUNCATED_LINE_COUNT} lines, "
                f"capped at 256KB or {self._size_label} if smaller, shown below:\n"
            )
            tail = f"\n{marker} [... remainder omitted ...]"
            return f"{header}\n{open_fence}\n{notice}{body}{tail}\n{fence}\n"

        return f"{header}\n{open_fence}\n{body}\n{fence}\n"
