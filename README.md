<p align="center">
    <img src="https://raw.githubusercontent.com/SPARTonScratch/cliolens/main/assets/cliolens-logo.png" width="256" alt="ClioLens logo">
</p>

<h1 align="center">ClioLens</h1>

<p align="center">Pack a project directory into one Markdown file for an AI chat.</p>

ClioLens writes a directory tree, file contents, and basic counts into one
Markdown file. You can attach that file to a web AI chat when the chat cannot
read your repo directly.

It runs locally, needs no API key, and has no telemetry. It does not change
the files it scans. The only file it writes is the dump.

## Why

Web AI chats can read uploaded files, but they usually cannot browse a local
repo. Pasting files one by one loses the directory structure. ClioLens puts
the useful parts in one file:

- `cliolens .` works without a config file.
- Build output, dependency folders, VCS data, and gitignored files are skipped
  by default.
- `--dry-run` lists what would be included, skipped, or pruned.
- The dump is plain Markdown with fenced code blocks and a token estimate.

## Requirements

- Python 3.10 or newer. On Windows 11, [uv](https://astral.sh/uv) can install
  and manage Python for you.
- Developed on Windows 11. Paths with spaces and Unicode are covered by tests.

## Installation

Prerequisites (one-time):

```powershell
# uv: manages Python and packages for you
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Install ClioLens. Open a new terminal after the steps above:

```powershell
uv tool install cliolens
cliolens --version   # verify
```

To pin a specific release:

```powershell
uv tool install cliolens==0.2.0
```

### From source (for contributors)

Requires Git to clone:

```powershell
git clone https://github.com/SPARTonScratch/cliolens
cd cliolens
```

To install the current checkout as a global command, run `uv tool install .`.
That installs a copy of the code as it is at install time. Later edits in the
checkout do not change the global `cliolens` command until you reinstall.

To work on ClioLens itself, use a project-local `.venv` instead:

```powershell
uv venv
uv pip install -e ".[dev]"
```

The editable install and the test tools live in that `.venv`. A global tool
install does not include pytest or ruff. From the repo root, `uv run pytest`
and `uv run ruff check src tests` use the project environment even when
`pytest` and `ruff` are not on PATH.

Upgrade with `uv tool upgrade cliolens`. Uninstall with
`uv tool uninstall cliolens`. Plain `pip install .` also works from a local
clone.

## Quickstart

```powershell
# Dump to Downloads/cliolens/ with a timestamped name
cliolens .

# Want it on stdout instead (to pipe or copy)?
cliolens . -o -

# Preview exactly what will be included before generating
cliolens . --dry-run

# Check against a 128K-token model window
cliolens . -t 128000
```

## CLI reference

```
cliolens [OPTIONS] [DIRECTORY]
```

| Flag | Default | Description |
|---|---|---|
| `DIRECTORY` | `.` | Root directory to scan |
| `-o, --output PATH` | Downloads/cliolens/ | Exact output file (overwritten), existing directory or trailing-slash directory; `-` for stdout |
| `--here` | off | Write a generated filename in the current directory |
| `--output-dir DIR` | none | Write a generated filename in DIR |
| `--no-timestamp` | off | Use a stable generated filename, overwriting it on each run |
| `--include-secrets` | off | Include secret files that built-in rules would exclude |
| `-m, --max-file-size SIZE` | `100KB` | Larger files are truncated with a notice (`B`/`KB`/`MB`/`GB`) |
| `-e, --exclude GLOB` | none | Extra exclude pattern, repeatable (`*.log`, `temp/`, `src/gen/*.py`) |
| `-n, --no-gitignore` | off | Ignore `.gitignore` files (built-in exclusions still apply) |
| `-f, --follow-symlinks` | off | Follow directory and outside-root file symlinks (loop-safe) |
| `-d, --dry-run` | off | Report include/skip decisions without generating output |
| `-t, --max-tokens N` | `0` | Warn on stderr if the estimate exceeds N |
| `--show-binary` | off | Include binary files as base64 text instead of placeholders |
| `--version` | n/a | Print version and exit |

## What gets excluded

By default, `.env`, `.env.*`, and `.envrc` are excluded except `.env.example`,
`.env.sample`, and `.env.template`. Private key files (`*.pem`, `*.key`,
`*.p12`, `*.pfx`, and common `id_rsa*`, `id_ed25519*`, `id_ecdsa*`,
`id_dsa*` names), `.npmrc`, `.pypirc`, `.netrc`, and `credentials.json`
are also excluded. These name-based rules are not a secret scanner: review
your dump before uploading it. `--include-secrets` lifts only these rules;
if `.env` is gitignored, use `--include-secrets --no-gitignore` to include it.

Always excluded: `.git`, `.svn`, `.hg`, `node_modules`, `vendor`,
`__pycache__`, `.mypy_cache`, `.pytest_cache`, `.ruff_cache`, `.venv`,
`venv`, `env`, `ENV`, `dist`, `build`, `target`, `.out`, `.idea`, `.vscode`,
`.DS_Store`, `Thumbs.db`, and files matching `*.pyc *.pyo *.class *.o *.so
*.dll *.exe *.bin *.lock`. Lockfiles are also excluded by name:
`package-lock.json`, `npm-shrinkwrap.json`, `pnpm-lock.yaml`, `go.sum`,
`uv.lock`, `poetry.lock`, `pipfile.lock`, `yarn.lock`, `composer.lock`,
`gemfile.lock`, `cargo.lock`, `mix.lock`, and `paket.lock`.

Next, ClioLens applies every `.gitignore` in the tree, including nested files,
`!` negations, and `**` patterns. This uses the `pathspec` library.

Last, your `--exclude` globs are matched against the full relative path, the
basename, or a path suffix. A `dir/` pattern prunes the whole directory.

The output file itself is also excluded, so a rerun does not dump the previous
dump. On Windows, matching is case-insensitive. The legacy
`cliolens project context.md` file is always excluded. So is any `.md` file
with `context` in the name whose first line is `# Project Context Dump`.

### Output locations and migration from 0.1

By default output goes to `Downloads/cliolens/` (on Windows, the redirected
Downloads known folder is respected). Names look like
`my-project-context-20261221-135402.md`; collisions receive `-2`, `-3`, etc.
Generated directories are created when writing, not in a dry run. If the
destination cannot be created or written, ClioLens fails rather than falling
back into the project.

Precedence is `-o -`, `-o FILE` or `-o DIR`, `--here`, `--output-dir DIR`,
`CLIOLENS_OUTPUT_DIR`, then the default. Set the environment variable to choose
a persistent destination. `--no-timestamp` instead writes and overwrites
`my-project-context.md`. Explicit `-o FILE` always overwrites.

This changes the 0.1 default. To reproduce the old path exactly, use
`-o "cliolens project context.md"`.

Binary files that pass the exclusion filters still appear in the tree and in
the counts. ClioLens checks the file extension first. If the extension is not
in its binary list, it checks the first 8KB of the file. By default, the File
Contents section shows a placeholder with the MIME type and size. With
`--show-binary`, that placeholder is replaced with base64 text, truncated at
`--max-file-size` if needed.

## Output format

````markdown
# Project Context Dump

## Metadata
- **Project Name:** my-app
- **Root Path:** C:\Users\Dev\my-app
- **Generated At:** 2026-08-01 18:40:05 -02:00
- **Files Scanned:** 142
- **Files Included:** 87
- **Files Skipped:** 55
- **Directories Pruned:** 4
- **Estimated Tokens:** 45,210 (~180,840 characters)
- **Total Source Size:** 312.4KB

---

## Directory Tree

```
my-app/
├── src/
│   └── main.py
└── README.md
```

---

## File Contents

### src/main.py

```python
def main():
    print("hello")
```

End of dump. Generated by cliolens v0.2.0
````

- Scanned means every file encountered outside pruned directories, including
  skipped files. Included means the file is in the dump, including truncated
  and binary files. Skipped means excluded or unreadable.
- Oversized files keep up to 50 lines, capped at 256KB or `--max-file-size`
  if smaller, plus a truncation banner.
- With `--show-binary`, binary placeholders are replaced with base64-encoded
  content in a code fence, truncated at `--max-file-size` if necessary.

## Token estimation

The token estimate is `ceil(characters / 4)`. On typical source code, expect
roughly 20% error compared with a real tokenizer. Diagnostics and warnings go
to stderr. Color is used when stderr is a TTY or `FORCE_COLOR` is set.
`NO_COLOR` turns it off. With `-o -`, stdout contains only the Markdown dump.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | Input/runtime error (missing directory, permission denied, bad output path) |
| `2` | Usage error (unknown flag, malformed/empty or `0` `--max-file-size`, empty `-o`/`--output-dir`, negative `--max-tokens`) |
| `130` | Interrupted (Ctrl+C) |

## Development

```powershell
uv venv                        # project-local environment (one-time)
uv pip install -e ".[dev]"     # editable install + test tooling
uv run pytest                  # unit + integration tests
uv run pytest --cov=cliolens   # with coverage
uv run ruff check src tests    # lint
```

```
src/cliolens/
├── cli.py        # argument parsing and error messages
├── scanner.py    # traversal, filter pipeline, binary detection, metadata
├── formatter.py  # tree rendering, Markdown assembly, content wrapping
└── utils.py      # token estimation, size formatting, path helpers
```

## License

MIT License, see [LICENSE](https://github.com/SPARTonScratch/cliolens/blob/main/LICENSE).
