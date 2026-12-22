from pathlib import Path

import pytest

from cliolens.cli import _output, _slug, build_parser, main
from cliolens.scanner import ProjectScanner


def test_output_precedence_and_collisions(make_project, tmp_path, monkeypatch):
    root = make_project({"a.txt": "a"}, root="My Project (v2)")
    parser = build_parser()
    monkeypatch.setenv("CLIOLENS_OUTPUT_DIR", str(tmp_path / "env"))
    args = parser.parse_args([str(root), "--output-dir", str(tmp_path / "dir"), "--here"])
    assert _output(args, root)[0].parent == tmp_path
    args = parser.parse_args([str(root), "--here", "-o", str(tmp_path / "exact")])
    assert _output(args, root) == (tmp_path / "exact", False)
    assert _slug(root) == "my-project-v2"
    assert main([str(root)]) == 0
    assert main([str(root)]) == 0
    assert len(list((tmp_path / "env").glob("*.md"))) == 2
    assert main([str(root), "--no-timestamp"]) == 0
    assert main([str(root), "--no-timestamp"]) == 0
    assert (tmp_path / "env" / "my-project-v2-context.md").exists()


def test_dry_run_no_directory(make_project, tmp_path, capsys):
    root = make_project({"a": "x"})
    dest = tmp_path / "missing"
    assert main([str(root), "--output-dir", str(dest), "--dry-run"]) == 0
    assert str(dest) in capsys.readouterr().out
    assert not dest.exists()


def test_secret_gitignore_and_dump_guards(make_project):
    root = make_project({
        ".env": "secret", ".env.example": "sample", ".env.local": "secret",
        ".gitignore": ".env\n", "secret.pem": "key", ".npmrc": "token",
        "cliolens project context.md": "old",
        "foo-context-20261221-135402.md": "# Project Context Dump\nsecret",
        "bar-context-20261221-135402.md": "ordinary doc",
        "empty/secret.key": "key", "node_modules/x": "x",
    })
    result = ProjectScanner(root, max_file_size=1000).scan()
    names = {e.relative_path for e in result.entries}
    assert ".env.example" in names and "bar-context-20261221-135402.md" in names
    assert not names.intersection({".env", ".env.local", "secret.pem", ".npmrc",
                                   "foo-context-20261221-135402.md"})
    assert "empty" not in result.directories
    assert result.directories_pruned == 1
    assert result.files_scanned == result.files_included + result.files_skipped
    enabled = ProjectScanner(root, max_file_size=1000, include_secrets=True).scan()
    assert ".env" not in {e.relative_path for e in enabled.entries}
    enabled = ProjectScanner(
        root, max_file_size=1000, include_secrets=True, use_gitignore=False
    ).scan()
    assert ".env" in {e.relative_path for e in enabled.entries}


def test_utf16_and_long_line(make_project):
    root = make_project({"utf.txt": "hello world".encode("utf-16"), "long.txt": "a" * 10000})
    result = ProjectScanner(root, max_file_size=100).scan()
    entries = {e.relative_path: e for e in result.entries}
    assert entries["utf.txt"].content == "hello world"
    assert not entries["utf.txt"].is_binary
    assert len(entries["long.txt"].content) <= 100
    assert entries["long.txt"].head_cut


def test_symlink_guards(make_project, tmp_path):
    root = make_project({"inside.txt": "inside"})
    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")
    try:
        (root / "external").symlink_to(outside)
        (root / "loop").symlink_to(root, target_is_directory=True)
        (root / "alias").symlink_to(root / "inside.txt")
    except OSError:
        pytest.skip("symlink creation unavailable")
    result = ProjectScanner(root, max_file_size=100, protect_paths={root / "inside.txt"}).scan()
    assert not result.entries
    assert result.directories_pruned == 1
    result = ProjectScanner(root, max_file_size=100, follow_symlinks=True).scan()
    assert "external" in {e.relative_path for e in result.entries}
    assert any("loop" in s.reason for s in result.skipped)


def test_generated_write_failure(make_project, tmp_path):
    root = make_project({"x": "x"})
    blocked = tmp_path / "not-a-directory"
    blocked.write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit):
        main([str(root), "--output-dir", str(blocked)])
    assert not list(Path(root).glob("*context*.md"))
