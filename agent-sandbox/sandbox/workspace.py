"""Per-run git working copies of the target repository.

Every command runs as a subprocess with an argument list (never a shell), a
timeout, a minimal environment without secrets and with caches switched off,
so that tool runs never leave stray files in the working copy.
"""

import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

BASELINE_TAG = "factory-baseline"
MAX_OUTPUT_CHARS = 20_000
IGNORED = ("__pycache__/", ".pytest_cache/", ".mypy_cache/", ".ruff_cache/", "*.pyc")
PRODUCTION_DIR = "shop"
TESTS_DIR = "tests"


class WorkspaceNotFoundError(Exception):
    pass


class UnsafePathError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class CommandResult:
    exit_code: int
    output: str


def truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    """Keep the end of long output – pytest and mypy put the summary last."""
    if len(text) <= limit:
        return text
    return f"[… zkráceno o {len(text) - limit} znaků …]\n" + text[-limit:]


class Workspaces:
    def __init__(self, root: Path, repo_url: str, timeout_seconds: int = 120) -> None:
        self._root = root
        self._repo_url = repo_url
        self._timeout = timeout_seconds
        self._locks: dict[int, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    @classmethod
    def from_env(cls) -> "Workspaces":
        return cls(
            root=Path(os.environ.get("SANDBOX_ROOT", "/work")),
            repo_url=os.environ["TARGET_REPO_URL"],
            timeout_seconds=int(os.environ.get("SANDBOX_COMMAND_TIMEOUT", "120")),
        )

    # --- lifecycle ---------------------------------------------------------------

    def path(self, run_id: int) -> Path:
        return self._root / f"run-{run_id}"

    def require(self, run_id: int) -> Path:
        path = self.path(run_id)
        if not (path / ".git").is_dir():
            raise WorkspaceNotFoundError(run_id)
        return path

    @contextmanager
    def locked(self, run_id: int) -> Iterator[None]:
        """Serialise all operations on one run's working copy."""
        with self._locks_guard:
            lock = self._locks.setdefault(run_id, threading.Lock())
        with lock:
            yield

    def prepare(self, run_id: int) -> bool:
        """Clone the target repository for the run; False when it already exists."""
        path = self.path(run_id)
        if (path / ".git").is_dir():
            return False
        if path.exists():
            shutil.rmtree(path)
        self._root.mkdir(parents=True, exist_ok=True)
        self._git(self._root, "clone", "--quiet", self._repo_url, path.name)
        self._git(path, "config", "user.name", "Dark Factory")
        self._git(path, "config", "user.email", "factory@localhost")
        self._git(path, "tag", BASELINE_TAG)
        (path / ".git" / "info" / "exclude").write_text("\n".join(IGNORED) + "\n")
        return True

    def delete(self, run_id: int) -> None:
        """Remove the working copy and every build exported from it."""
        shutil.rmtree(self.path(run_id), ignore_errors=True)
        for release in (self._root / "releases").glob(f"run-{run_id}-*"):
            shutil.rmtree(release, ignore_errors=True)

    # --- facts for the orchestrator ------------------------------------------------

    def checkpoint(self, run_id: int) -> None:
        path = self.require(run_id)
        self._git(path, "add", "--all")
        self._git(path, "commit", "--quiet", "--allow-empty", "--no-verify", "-m", "checkpoint")

    def changed_files(self, run_id: int) -> list[str]:
        """Files added, modified or deleted since the last checkpoint.

        Both names of a rename are reported, so moving a test elsewhere still
        counts as touching the test.
        """
        path = self.require(run_id)
        out = self._git(path, "status", "--porcelain=v1", "-z", "--untracked-files=all")
        entries = [entry for entry in out.split("\0") if entry]
        files: list[str] = []
        original_follows = False
        for entry in entries:
            if original_follows:  # -z puts a rename's original name in its own entry
                files.append(entry)
                original_follows = False
                continue
            status, name = entry[:2], entry[3:]
            files.append(name)
            original_follows = "R" in status or "C" in status
        return sorted(set(files))

    def revert(self, run_id: int) -> None:
        path = self.require(run_id)
        self._git(path, "reset", "--quiet", "--hard", "HEAD")
        self._git(path, "clean", "--quiet", "-fd")

    def diff(self, run_id: int) -> str:
        """Everything changed against the original repository, new files included."""
        path = self.require(run_id)
        self._git(path, "add", "--all")
        return self._git(path, "diff", "--cached", BASELINE_TAG)

    def verify_red(self, run_id: int, test_file: str) -> tuple[bool, str]:
        """Does the test fail (pytest exit code 1) on the unmodified production code?"""
        path = self.require(run_id)
        target = resolve_inside(path, test_file)
        if not target.is_file():
            return False, f"Soubor {test_file} neexistuje."
        modified = self._git(path, "diff", "--name-only", BASELINE_TAG, "--", PRODUCTION_DIR)
        added = self._git(path, "ls-files", "--others", "--exclude-standard", "--", PRODUCTION_DIR)
        if modified.strip() or added.strip():
            return False, "Produkční kód už není původní – červený test nejde ověřit."
        result = self.pytest(run_id, test_file)
        if result.exit_code == 1:
            return True, result.output
        return False, f"pytest skončil kódem {result.exit_code} (očekáván 1).\n{result.output}"

    # --- tools -----------------------------------------------------------------------

    def pytest(self, run_id: int, target: str = "") -> CommandResult:
        path = self.require(run_id)
        args = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
        if target:
            args.append(str(resolve_inside(path, target).relative_to(path)))
        return self._run(path, args)

    def ruff(self, run_id: int) -> CommandResult:
        path = self.require(run_id)
        return self._run(
            path,
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--no-cache",
                "--output-format",
                "concise",
                PRODUCTION_DIR,
            ],
        )

    def lint(self, run_id: int) -> CommandResult:
        """`ruff check` of code and tests – the same check the repository's CI runs."""
        path = self.require(run_id)
        return self._run(
            path,
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--no-cache",
                "--output-format",
                "concise",
                PRODUCTION_DIR,
                TESTS_DIR,
            ],
        )

    def mypy(self, run_id: int) -> CommandResult:
        path = self.require(run_id)
        args = [sys.executable, "-m", "mypy", "--cache-dir", os.devnull]
        return self._run(path, [*args, "--ignore-missing-imports", PRODUCTION_DIR])

    def tracked_at_baseline(self, run_id: int, relative: str) -> bool:
        path = self.require(run_id)
        result = self._run(path, ["git", "cat-file", "-e", f"{BASELINE_TAG}:{relative}"])
        return result.exit_code == 0

    def list_files(self, run_id: int) -> list[str]:
        path = self.require(run_id)
        out = self._git(path, "ls-files", "--cached", "--others", "--exclude-standard")
        return sorted(line for line in out.splitlines() if (path / line).is_file())

    # --- builds for staging and changes for the integrator ----------------------------

    def release(self, run_id: int, ref: str) -> Path:
        """Export the original (`baseline`) or the patched (`current`) tree for staging."""
        path = self.require(run_id)
        target = self._root / "releases" / f"run-{run_id}-{ref}"
        shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True)
        if ref == "baseline":
            names = self._git(path, "ls-tree", "-r", "--name-only", "-z", BASELINE_TAG)
            for name in filter(None, names.split("\0")):
                blob = self._git_bytes(path, "show", f"{BASELINE_TAG}:{name}")
                _write(target / name, blob)
        elif ref == "current":
            for name in self.list_files(run_id):
                _write(target / name, (path / name).read_bytes())
        else:
            raise ValueError(f"Neznámá verze {ref!r} (baseline | current).")
        return target

    def changes(self, run_id: int) -> list[tuple[str, bytes | None]]:
        """Every file that differs from the original repository; None = deleted."""
        path = self.require(run_id)
        self._git(path, "add", "--all")
        out = self._git(
            path, "diff", "--cached", "--no-renames", "--name-status", "-z", BASELINE_TAG
        )
        fields = [field for field in out.split("\0") if field]
        result: list[tuple[str, bytes | None]] = []
        for status, name in zip(fields[0::2], fields[1::2], strict=True):
            result.append((name, None if status == "D" else (path / name).read_bytes()))
        return result

    # --- process helpers ---------------------------------------------------------------

    def _git_bytes(self, cwd: Path, *args: str) -> bytes:
        completed = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, timeout=self._timeout, check=False
        )
        if completed.returncode != 0:
            raise RuntimeError(f"git {args[0]} selhal: {completed.stderr.decode(errors='replace')}")
        return completed.stdout

    def _git(self, cwd: Path, *args: str) -> str:
        result = self._run(cwd, ["git", *args])
        if result.exit_code != 0:
            raise RuntimeError(f"git {args[0]} selhal: {result.output.strip()}")
        return result.output

    def _run(self, cwd: Path, args: Sequence[str]) -> CommandResult:
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": "/tmp",  # noqa: S108 – a throwaway HOME, no credentials live there
            "LANG": "C.UTF-8",
            "PYTHONDONTWRITEBYTECODE": "1",
            "GIT_TERMINAL_PROMPT": "0",
        }
        try:
            completed = subprocess.run(
                list(args),
                cwd=cwd,
                env=env,
                capture_output=True,
                text=True,
                timeout=self._timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return CommandResult(124, f"Příkaz překročil časový limit {self._timeout} s.")
        return CommandResult(completed.returncode, truncate(completed.stdout + completed.stderr))


def resolve_inside(workspace: Path, relative: str) -> Path:
    """Resolve a model-supplied path, refusing anything outside the working copy or in .git."""
    if not relative or "\\" in relative or "\0" in relative:
        raise UnsafePathError(f"Neplatná cesta: {relative!r}")
    pure = PurePosixPath(relative)
    if pure.is_absolute() or ".." in pure.parts or ".git" in pure.parts:
        raise UnsafePathError(f"Cesta mimo pracovní kopii: {relative!r}")
    root = workspace.resolve()
    target = (workspace / pure).resolve()
    if not target.is_relative_to(root) or target == root:
        raise UnsafePathError(f"Cesta mimo pracovní kopii: {relative!r}")
    return target


def _write(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
