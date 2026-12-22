import pytest

from cliolens.cli import main


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "0.2.0" in capsys.readouterr().out


def test_basic_dump_to_file(make_project, tmp_path, capsys):
    root = make_project({"hello.py": "print('hello')\n"})
    out = tmp_path / "ctx.md"
    assert main([str(root), "-o", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "# Project Context Dump" in text
    assert "### hello.py" in text
    assert "context dump complete" in capsys.readouterr().err


def test_stdout_output(make_project, capsys):
    root = make_project({"a.py": "x = 1\n"})
    assert main([str(root), "-o", "-"]) == 0
    captured = capsys.readouterr()
    assert "# Project Context Dump" in captured.out
    assert "### a.py" in captured.out


def test_missing_directory(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path / "nope")])
    assert exc.value.code == 1
    assert "does not exist" in capsys.readouterr().err


def test_file_instead_of_directory(make_project, capsys):
    root = make_project({"a.txt": "x"})
    with pytest.raises(SystemExit) as exc:
        main([str(root / "a.txt")])
    assert exc.value.code == 1
    assert "is a file" in capsys.readouterr().err


def test_output_path_is_directory(make_project, capsys):
    root = make_project({"a.txt": "x"})
    assert main([str(root), "-o", str(root)]) == 0
    assert len(list(root.glob("demo-context-*.md"))) == 1


def test_invalid_size_is_usage_error(make_project):
    root = make_project({"a.txt": "x"})
    with pytest.raises(SystemExit) as exc:
        main([str(root), "-m", "banana"])
    assert exc.value.code == 2  # argparse convention for bad flag values


def test_empty_output_is_usage_error(make_project):
    root = make_project({"a.txt": "x"})
    with pytest.raises(SystemExit) as exc:
        main([str(root), "-o", ""])
    assert exc.value.code == 2


def test_empty_output_dir_is_usage_error(make_project):
    root = make_project({"a.txt": "x"})
    with pytest.raises(SystemExit) as exc:
        main([str(root), "--output-dir", ""])
    assert exc.value.code == 2


def test_zero_max_file_size_is_usage_error(make_project):
    root = make_project({"a.txt": "x"})
    with pytest.raises(SystemExit) as exc:
        main([str(root), "-m", "0"])
    assert exc.value.code == 2


def test_dry_run_splits_skipped_files_and_pruned_dirs(make_project, capsys):
    root = make_project({
        "keep.py": "x = 1\n",
        ".env": "secret\n",
        "node_modules/junk.js": "junk\n",
    })
    assert main([str(root), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "would skip files (1):" in out
    assert "would prune directories (1):" in out
    assert ".env" in out
    assert "node_modules/" in out


def test_max_tokens_warning_uses_document_tokens(make_project, capsys):
    root = make_project({
        "huge.py": "x" * 4000,
        "mid.py": "y" * 2000,
        "small.py": "z" * 100,
    })
    # Document exceeds 900 tokens, but the last contributor (small.py, about
    # 25 tokens) is under the limit. Shadowing would suppress the warning.
    assert main([str(root), "-o", "-", "-t", "900"]) == 0
    assert "WARNING" in capsys.readouterr().err


def test_largest_content_contributors_excludes_binary_placeholder(make_project, tmp_path, capsys):
    root = make_project({
        "real.py": "x = 1\n" * 200,
        "huge.png": b"\x89PNG\x00\x00" + b"\x00" * 10_000,
    })
    out = tmp_path / "ctx.md"
    assert main([str(root), "-o", str(out)]) == 0
    err = capsys.readouterr().err
    assert "largest content contributors:" in err
    assert "real.py" in err
    assert "huge.png" not in err


def test_relative_default_downloads_fails(make_project, monkeypatch, capsys):
    from pathlib import Path

    import cliolens.cli as cli

    root = make_project({"a.txt": "x"})
    monkeypatch.delenv("CLIOLENS_OUTPUT_DIR")
    monkeypatch.setattr(cli, "_downloads", lambda: Path("relative/Downloads"))
    with pytest.raises(SystemExit) as exc:
        main([str(root)])
    assert exc.value.code == 1
    assert "not absolute" in capsys.readouterr().err


def test_interrupt_message_does_not_claim_no_output_written(make_project, monkeypatch, capsys):
    import cliolens.cli as cli

    def boom(argv):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "_run", boom)
    root = make_project({"a.txt": "x"})
    assert main([str(root)]) == 130
    err = capsys.readouterr().err
    assert "interrupted" in err
    assert "no output written" not in err


def test_dry_run_writes_nothing(make_project, tmp_path, capsys):
    root = make_project({"a.py": "x = 1\n"})
    out = tmp_path / "should_not_exist.md"
    assert main([str(root), "--dry-run", "-o", str(out)]) == 0
    assert not out.exists()
    text = capsys.readouterr().out
    assert "would include" in text
    assert "a.py" in text


def test_max_tokens_warning(make_project, capsys):
    root = make_project({"a.py": "x = 1\n"})
    assert main([str(root), "-o", "-", "-t", "1"]) == 0
    assert "WARNING" in capsys.readouterr().err


def test_exclude_flag(make_project, capsys):
    root = make_project({"keep.py": "1", "drop.test.js": "2"})
    assert main([str(root), "-o", "-", "-e", "*.test.js"]) == 0
    out = capsys.readouterr().out
    assert "### keep.py" in out
    assert "drop.test.js" not in out


def test_overwrite_existing_output(make_project, tmp_path):
    root = make_project({"a.py": "x = 1\n"})
    out = tmp_path / "ctx.md"
    out.write_text("stale", encoding="utf-8")
    assert main([str(root), "-o", str(out)]) == 0
    assert "stale" not in out.read_text(encoding="utf-8")


def test_default_output_filename(make_project, tmp_path):
    root = make_project({"a.py": "x = 1\n"})
    assert main([str(root)]) == 0
    out, = (tmp_path / "output").glob("demo-context-*.md")
    assert "# Project Context Dump" in out.read_text(encoding="utf-8")


def test_binary_placeholder_without_flag(make_project, tmp_path):
    root = make_project({"a.py": "x = 1\n", "img.png": b"\x89PNG\x00\x00"})
    out = tmp_path / "ctx.md"
    assert main([str(root), "-o", str(out)]) == 0
    doc = out.read_text(encoding="utf-8")
    assert "img.png" in doc                # present in tree
    assert "[Binary file:" in doc          # placeholder always shown
    assert "content omitted" in doc        # no actual content


def test_show_binary_dumps_base64(make_project, tmp_path):
    root = make_project({"a.py": "x = 1\n", "img.png": b"\x89PNG\x00\x00"})
    out = tmp_path / "ctx.md"
    assert main([str(root), "-o", str(out), "--show-binary"]) == 0
    doc = out.read_text(encoding="utf-8")
    assert "img.png" in doc                # present in tree
    assert "content omitted" not in doc    # placeholder NOT shown
    assert "iVBORwAA" in doc              # base64 of b"\x89PNG\x00\x00"
