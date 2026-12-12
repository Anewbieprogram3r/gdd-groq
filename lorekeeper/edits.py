"""
Safely edit a GDD file: swap one exact piece of text, or refuse.

This is the only code that writes to the GDD. It has no AI in it on purpose: the
model only *suggests* an edit (ideas.propose_fix), and this function decides whether
it is safe to apply. Every check runs before the file is opened for writing, so a
refused edit never touches the file. Undo an applied edit with `git checkout <file>`.
"""

from pathlib import Path

EDITABLE = {".md", ".txt"}   # PDF and Word files can't be safely rewritten in place


def apply_edit(path, before, after, root="docs") -> str:
    """Replace the exact text `before` with `after` in `path`, and return a status message.

    Raises ValueError (and leaves the file untouched) if:
    1. the file is outside `root` (the model picks the file name, so keep it inside docs/)
    2. the file isn't .md or .txt
    3. the file doesn't exist
    4. `before` is empty
    5. `before` appears 0 times or more than once (ambiguous)

    Windows line endings (\\r\\n) are kept as they are.
    """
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

    # newline="" stops Python from converting \r\n, so the file's line endings survive.
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()

    # 5. exactly once
    count = text.count(before)
    if count != 1:
        raise ValueError(f"Expected the text once in {path.name}, found it {count} times")

    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace(before, after))
    return f"Updated {path.name}."
