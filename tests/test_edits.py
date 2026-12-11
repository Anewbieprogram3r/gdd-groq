"""
Tests for safely editing a GDD file (lorekeeper/edits.py).

    apply_edit(path, before, after, root="docs") -> str

Swaps the exact text `before` for `after` in a .md or .txt file inside `root`,
and returns a short message for the user. It refuses (raises ValueError and leaves
the file untouched) whenever the edit could be ambiguous or unsafe.
No AI here: this is plain Python, so these tests run instantly.
"""

import pytest

from lorekeeper.edits import apply_edit

GDD_TEXT = (
    "# Sample GDD\n"
    "\n"
    "## Locked Room\n"
    "Requires 2 keys: Key #1 from the Bathroom, Key #2 from Nancie.\n"
    "\n"
    "## Nancie\n"
    "Nancie is the miniboss. She drops Key #2.\n"
)


@pytest.fixture
def gdd(tmp_path):
    path = tmp_path / "gdd.md"
    path.write_text(GDD_TEXT, encoding="utf-8")
    return path


# ---------- the happy path ----------

def test_replaces_the_text(gdd, tmp_path):
    apply_edit(gdd, "Requires 2 keys", "Requires 3 keys", root=tmp_path)
    assert "Requires 3 keys" in gdd.read_text(encoding="utf-8")
    assert "Requires 2 keys" not in gdd.read_text(encoding="utf-8")


def test_rest_of_file_is_unchanged(gdd, tmp_path):
    apply_edit(gdd, "Requires 2 keys", "Requires 3 keys", root=tmp_path)
    expected = GDD_TEXT.replace("Requires 2 keys", "Requires 3 keys")
    assert gdd.read_text(encoding="utf-8") == expected


def test_returns_a_message_naming_the_file(gdd, tmp_path):
    message = apply_edit(gdd, "Requires 2 keys", "Requires 3 keys", root=tmp_path)
    assert "gdd.md" in message


def test_works_on_txt_files(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("Garlic repels Type A ghosts.", encoding="utf-8")
    apply_edit(path, "Type A", "Type B", root=tmp_path)
    assert path.read_text(encoding="utf-8") == "Garlic repels Type B ghosts."


def test_windows_line_endings_are_kept(tmp_path):
    path = tmp_path / "win.md"
    path.write_bytes(b"## Combat\r\nMelee beats Type A.\r\nRanged beats Type B.\r\n")
    apply_edit(path, "Melee beats Type A.", "Melee beats Type A ghosts.", root=tmp_path)
    assert path.read_bytes() == b"## Combat\r\nMelee beats Type A ghosts.\r\nRanged beats Type B.\r\n"


# ---------- refusing unsafe edits (file must stay exactly the same) ----------

def test_text_not_found_is_refused(gdd, tmp_path):
    with pytest.raises(ValueError):
        apply_edit(gdd, "Requires 5 keys", "Requires 3 keys", root=tmp_path)
    assert gdd.read_text(encoding="utf-8") == GDD_TEXT


def test_text_found_twice_is_refused(gdd, tmp_path):
    """'Key #2' appears in two sections: we can't know which one the model meant."""
    with pytest.raises(ValueError):
        apply_edit(gdd, "Key #2", "Key #3", root=tmp_path)
    assert gdd.read_text(encoding="utf-8") == GDD_TEXT


def test_empty_before_is_refused(gdd, tmp_path):
    with pytest.raises(ValueError):
        apply_edit(gdd, "   ", "anything", root=tmp_path)
    assert gdd.read_text(encoding="utf-8") == GDD_TEXT


@pytest.mark.parametrize("name", ["gdd.pdf", "gdd.docx"])
def test_pdf_and_docx_are_refused(tmp_path, name):
    path = tmp_path / name
    path.write_bytes(b"binary stuff Requires 2 keys")
    with pytest.raises(ValueError):
        apply_edit(path, "Requires 2 keys", "Requires 3 keys", root=tmp_path)
    assert path.read_bytes() == b"binary stuff Requires 2 keys"


def test_file_outside_root_is_refused(tmp_path):
    """The model suggests the file name, so never let it point outside docs/."""
    root = tmp_path / "docs"
    root.mkdir()
    outside = tmp_path / "secret.md"
    outside.write_text("Requires 2 keys", encoding="utf-8")
    with pytest.raises(ValueError):
        apply_edit(outside, "Requires 2 keys", "Requires 3 keys", root=root)
    assert outside.read_text(encoding="utf-8") == "Requires 2 keys"


def test_missing_file_is_refused(tmp_path):
    with pytest.raises(ValueError):
        apply_edit(tmp_path / "nope.md", "a", "b", root=tmp_path)
