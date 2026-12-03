"""Minimal reader of `git diff` output: split it per file and apply a file's hunks.

Used to turn a stored run (its final diff) back into whole files for a recording.
Only what `git diff` of a workspace produces is supported: modified, new and
deleted text files with exact context.
"""

import re
from dataclasses import dataclass

_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_NO_NEWLINE = "\\ No newline at end of file"


class PatchError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class FilePatch:
    path: str
    is_new: bool
    is_deleted: bool
    hunks: tuple[tuple[str, ...], ...]  # each hunk: header line + body lines


def split_diff(diff: str) -> list[FilePatch]:
    """Split a multi-file `git diff` into one patch per file."""
    patches: list[FilePatch] = []
    for chunk in re.split(r"^(?=diff --git )", diff, flags=re.MULTILINE):
        if not chunk.startswith("diff --git "):
            continue
        lines = chunk.splitlines()
        path = ""
        is_new = is_deleted = False
        hunks: list[list[str]] = []
        for line in lines[1:]:
            if hunks:
                if line.startswith("@@"):
                    hunks.append([line])
                else:
                    hunks[-1].append(line)
            elif line.startswith("new file mode"):
                is_new = True
            elif line.startswith("deleted file mode"):
                is_deleted = True
            elif line.startswith("+++ "):
                target = line[4:]
                path = target[2:] if target.startswith("b/") else path
            elif line.startswith("--- ") and line[4:].startswith("a/"):
                path = line[6:]
            elif line.startswith("@@"):
                hunks.append([line])
        if not path:
            raise PatchError(f"Diff bez cesty k souboru: {lines[0]}")
        patches.append(FilePatch(path, is_new, is_deleted, tuple(tuple(h) for h in hunks)))
    return patches


def apply_patch(original: str, patch: FilePatch) -> str | None:
    """New content of the file, or `None` when the patch deletes it."""
    if patch.is_deleted:
        return None
    source = [] if patch.is_new else original.splitlines(keepends=True)
    result: list[str] = []
    position = 0  # index into `source` of the next line not yet copied
    for hunk in patch.hunks:
        match = _HUNK.match(hunk[0])
        if match is None:
            raise PatchError(f"Neplatná hlavička hunku: {hunk[0]}")
        start = int(match.group(1))
        count = 1 if match.group(2) is None else int(match.group(2))
        old_start = start - 1 if count else start  # git writes "-0,0" for empty files
        if old_start < position:
            raise PatchError(f"Hunky se překrývají v {patch.path}.")
        result.extend(source[position:old_start])
        position = old_start
        body = list(hunk[1:])
        for index, line in enumerate(body):
            if line == _NO_NEWLINE:
                continue
            text = line[1:]
            ends_file = index + 1 < len(body) and body[index + 1] == _NO_NEWLINE
            text_nl = text if ends_file else text + "\n"
            if line.startswith(" ") or line == "":
                _expect(source, position, text_nl, patch.path)
                result.append(source[position])
                position += 1
            elif line.startswith("-"):
                _expect(source, position, text_nl, patch.path)
                position += 1
            elif line.startswith("+"):
                result.append(text_nl)
            else:
                raise PatchError(f"Neznámý řádek diffu v {patch.path}: {line!r}")
    result.extend(source[position:])
    return "".join(result)


def _expect(source: list[str], position: int, line: str, path: str) -> None:
    actual = source[position] if position < len(source) else None
    if actual is None or actual.rstrip("\n") != line.rstrip("\n"):
        raise PatchError(f"Kontext diffu nesedí v {path} na řádku {position + 1}.")
