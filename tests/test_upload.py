"""
Tests for the upload feature (lorekeeper/uploads.py).

Run from the repo root:  python -m pytest
Each test gets its own empty temporary folder (pytest's tmp_path),
so the real docs/ folder is never touched.
"""

from pathlib import Path

from lorekeeper.uploads import save_uploads

FIXTURES = Path(__file__).parent / "fixtures"


def test_allowed_file_is_copied(tmp_path):
    msg = save_uploads([str(FIXTURES / "garlic.txt")], str(tmp_path))

    assert (tmp_path / "garlic.txt").exists()
    assert (tmp_path / "garlic.txt").read_text() == (FIXTURES / "garlic.txt").read_text()
    assert "garlic.txt" in msg


def test_several_files_at_once(tmp_path):
    files = [str(FIXTURES / "garlic.txt"), str(FIXTURES / "notes.md")]
    save_uploads(files, str(tmp_path))

    assert sorted(p.name for p in tmp_path.iterdir()) == ["garlic.txt", "notes.md"]


def test_unsupported_file_is_skipped(tmp_path):
    msg = save_uploads([str(FIXTURES / "unsupported.csv")], str(tmp_path))

    assert not (tmp_path / "unsupported.csv").exists()
    assert "Skipped: unsupported.csv" in msg


def test_mixed_allowed_and_unsupported(tmp_path):
    files = [str(FIXTURES / "garlic.txt"), str(FIXTURES / "unsupported.csv")]
    msg = save_uploads(files, str(tmp_path))

    assert [p.name for p in tmp_path.iterdir()] == ["garlic.txt"]
    assert "Added: garlic.txt" in msg
    assert "Skipped: unsupported.csv" in msg


def test_no_files(tmp_path):
    assert save_uploads([], str(tmp_path)) == "No files selected."
    assert save_uploads(None, str(tmp_path)) == "No files selected."


def test_creates_upload_folder_if_missing(tmp_path):
    target = tmp_path / "uploads"            # does not exist yet
    save_uploads([str(FIXTURES / "garlic.txt")], str(target))

    assert (target / "garlic.txt").exists()


def test_extension_check_ignores_case(tmp_path):
    upper = tmp_path / "src" / "NOTES.MD"
    upper.parent.mkdir()
    upper.write_text("# Upper case extension\n")
    out = tmp_path / "out"
    save_uploads([str(upper)], str(out))

    assert (out / "NOTES.MD").exists()
