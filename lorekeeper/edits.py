"""Safely edit a GDD file: swap one exact piece of text, or refuse."""

from pathlib import Path

EDITABLE = {".md", ".txt"}


def apply_edit(path, before, after, root="docs") -> str:
    path = Path(path).resolve()
    root = Path(root).resolve()

    # 1. must be inside root (e.g. docs/)
    if root not in path.parents:
        raise ValueError(f"{path.name} is outside {root.name}/")
    # 2. only text files
    if path.suffix.lower() not in EDITABLE:
        raise ValueError(f"Can't edit {path.suffix} files, only .md and .txt")
    # 3. must exist
    if not path.is_file():
        raise ValueError(f"{path.name} not found")
    # 4. something to replace
    if not before.strip():
        raise ValueError("Nothing to replace")

    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()

    # 5. exactly once
    count = text.count(before)
    if count != 1:
        raise ValueError(f"Expected the text once in {path.name}, found it {count} times")

    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace(before, after))
    return f"Updated {path.name}."