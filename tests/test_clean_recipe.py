"""The cleanup recipe must never target a tracked repository file (#663)."""

from __future__ import annotations

import glob
import shlex
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _tracked_paths() -> set[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=REPO,
        check=True,
        capture_output=True,
    )
    return {(REPO / path.decode()).resolve() for path in result.stdout.split(b"\0") if path}


def _clean_commands() -> list[list[str]]:
    result = subprocess.run(
        ["just", "--no-dotenv", "--dry-run", "clean"],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    )
    commands = [
        shlex.split(line)
        for stream in (result.stdout, result.stderr)
        for line in stream.splitlines()
        if line.strip()
    ]
    assert commands, "just --dry-run clean produced no commands to audit"
    return commands


def test_clean_targets_no_tracked_files():
    """Expand every cleanup target and compare it with the Git index.

    This catches both an explicit tracked path and a broad glob such as
    ``docs/*.md``. New cleanup commands must stay simple enough for this audit;
    dynamic shell expressions would make a destructive recipe harder to review.
    """
    tracked = _tracked_paths()
    offenders: set[Path] = set()

    for command in _clean_commands():
        assert (
            command[:2] == ["rm", "-rf"] and len(command) > 2
        ), f"unaudited clean command: {command}"
        for target in command[2:]:
            assert not any(
                token in target for token in ("$", "`", "$(")
            ), f"clean target must be an explicit path or glob: {target}"
            matches = glob.glob(str(REPO / target), recursive=True)
            for match in matches:
                root = Path(match).resolve()
                # is_relative_to covers the target itself and all tracked descendants.
                offenders.update(path for path in tracked if path.is_relative_to(root))

    assert not offenders, "clean would delete tracked files:\n" + "\n".join(
        str(path.relative_to(REPO)) for path in sorted(offenders)
    )


def test_clean_keeps_tracked_datamodel_and_documentation_out_of_its_commands():
    rendered = "\n".join(" ".join(command) for command in _clean_commands())

    assert "src/communitymech/datamodel" not in rendered
    assert "docs/" not in rendered


@pytest.mark.parametrize("stream", ["stderr", "stdout"])
def test_clean_audit_catches_tracked_descendants(tmp_path, monkeypatch, stream):
    tracked = tmp_path / "docs" / "guide.md"
    tracked.parent.mkdir()
    tracked.touch()
    (tmp_path / "scratch").mkdir()
    monkeypatch.setitem(globals(), "REPO", tmp_path.resolve())
    monkeypatch.setitem(globals(), "_tracked_paths", lambda: {tracked.resolve()})
    result = subprocess.CompletedProcess([], 0, stdout="", stderr="")

    def dry_run(command, **kwargs):
        assert "--dry-run" in command and command[-1] == "clean"
        return result

    monkeypatch.setattr(subprocess, "run", dry_run)
    setattr(result, stream, "rm -rf scratch\n")
    test_clean_targets_no_tracked_files()
    for target in ("docs", "./docs", "do*", "docs/guide.md"):
        setattr(result, stream, f"rm -rf scratch {target}\n")
        with pytest.raises(AssertionError, match="docs/guide.md"):
            test_clean_targets_no_tracked_files()
        setattr(result, stream, "rm -rf scratch\n")
        test_clean_targets_no_tracked_files()


def test_clean_audit_rejects_an_empty_dry_run(monkeypatch):
    empty = subprocess.CompletedProcess([], 0, stdout=" \n", stderr="\n")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: empty)
    with pytest.raises(AssertionError, match="no commands"):
        _clean_commands()
