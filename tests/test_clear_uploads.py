"""
Tests for the Clear uploads button (lorekeeper/uploads.py).

API:
    clear_uploads(upload_dir) -> str
        Deletes every FILE inside upload_dir (including files in subfolders),
        keeps the folder itself, and touches nothing outside it.
        Returns "Removed 3 file(s): a.md, b.docx, c.pdf." or "No uploads to clear."
        A missing folder is fine: "No uploads to clear."

Each test uses its own tmp_path, so the real docs/ folder is never touched.
"""

from lorekeeper.uploads import clear_uploads, save_uploads


def make_uploads(tmp_path):
    docs = tmp_path / "docs"
    uploads = docs / "uploads"
    uploads.mkdir(parents=True)
    (docs / "Main_GDD.md").write_text("# Main GDD", encoding="utf-8")   # NOT an upload
    (uploads / "a.md").write_text("a", encoding="utf-8")
    (uploads / "b.docx").write_bytes(b"fake")
    return docs, uploads


def test_removes_every_uploaded_file(tmp_path):
    _, uploads = make_uploads(tmp_path)
    clear_uploads(uploads)
    assert list(uploads.iterdir()) == []


def test_keeps_the_folder_itself(tmp_path):
    _, uploads = make_uploads(tmp_path)
    clear_uploads(uploads)
    assert uploads.is_dir()


def test_never_touches_files_outside_the_upload_folder(tmp_path):
    docs, uploads = make_uploads(tmp_path)
    clear_uploads(uploads)
    assert (docs / "Main_GDD.md").read_text(encoding="utf-8") == "# Main GDD"


def test_message_counts_and_names_the_files(tmp_path):
    _, uploads = make_uploads(tmp_path)
    msg = clear_uploads(uploads)
    assert "2" in msg
    assert "a.md" in msg and "b.docx" in msg


def test_files_in_subfolders_are_removed_too(tmp_path):
    _, uploads = make_uploads(tmp_path)
    (uploads / "old").mkdir()
    (uploads / "old" / "c.pdf").write_bytes(b"fake")
    msg = clear_uploads(uploads)
    assert not any(p.is_file() for p in uploads.rglob("*"))
    assert "c.pdf" in msg


def test_empty_folder(tmp_path):
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    assert clear_uploads(uploads) == "No uploads to clear."


def test_missing_folder_does_not_crash(tmp_path):
    assert clear_uploads(tmp_path / "nope") == "No uploads to clear."


def test_accepts_a_string_path_and_works_with_save_uploads(tmp_path):
    src = tmp_path / "notes.md"
    src.write_text("# Notes", encoding="utf-8")
    uploads = tmp_path / "uploads"
    save_uploads([str(src)], str(uploads))
    assert "notes.md" in clear_uploads(str(uploads))
    assert not (uploads / "notes.md").exists()
