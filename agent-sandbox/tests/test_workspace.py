from pathlib import Path

import pytest

from sandbox.workspace import UnsafePathError, Workspaces, resolve_inside, truncate


def test_truncate_keeps_the_end() -> None:
    text = "a" * 50 + "SUMMARY"

    short = truncate(text, limit=10)

    assert short.endswith("aaaSUMMARY")
    assert "zkráceno o 47 znaků" in short
    assert truncate("ok", limit=10) == "ok"


def test_symlink_escape_is_refused(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (workspace / "link").symlink_to(tmp_path)

    with pytest.raises(UnsafePathError):
        resolve_inside(workspace, "link/secret.txt")


def test_changed_files_handles_renames_and_deletions(workspaces: Workspaces) -> None:
    workspaces.prepare(1)
    path = workspaces.path(1)
    (path / "shop" / "pricing.py").rename(path / "shop" / "prices.py")
    (path / "tests" / "test_basic.py").unlink()
    workspaces.diff(1)  # stages everything, so git reports the rename as R

    assert workspaces.changed_files(1) == [
        "shop/prices.py",
        "shop/pricing.py",
        "tests/test_basic.py",
    ]


def test_command_timeout_is_reported(origin: Path, tmp_path: Path) -> None:
    slow = Workspaces(root=tmp_path / "slow", repo_url=str(origin), timeout_seconds=1)
    slow.prepare(1)
    (slow.path(1) / "tests" / "test_slow.py").write_text(
        "import time\n\n\ndef test_slow():\n    time.sleep(5)\n"
    )

    result = slow.pytest(1, "tests/test_slow.py")

    assert result.exit_code == 124
    assert "časový limit" in result.output


def test_moving_a_test_away_still_reports_the_test(workspaces: Workspaces) -> None:
    workspaces.prepare(1)
    path = workspaces.path(1)
    (path / "tests" / "test_basic.py").rename(path / "shop" / "helpers.py")
    workspaces.diff(1)

    assert "tests/test_basic.py" in workspaces.changed_files(1)
