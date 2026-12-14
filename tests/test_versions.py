"""Tests for lorekeeper/versions.py: numbered snapshots of a GDD (v1, v2, ...) that can be
listed, read, compared and restored.

Layout on disk:  <store>/<GDD file name>/v1.md, v2.md, ... plus <store>/<GDD file name>/log.json
Everything runs in pytest's tmp_path, so no real GDD is touched.
"""
import pytest

from lorekeeper.versions import (diff_versions, list_versions, read_version,
                                 restore_version, save_version)

TEXT = "# Lamp Room\nThe Lamp Room requires 3 keys.\n"
EDITED = "# Lamp Room\nThe Lamp Room requires 2 keys.\n"


@pytest.fixture
def gdd(tmp_path):
    """A small GDD file in a fake docs/ folder."""
    path = tmp_path / "docs" / "Lantern_Tide_GDD.md"
    path.parent.mkdir()
    path.write_text(TEXT, encoding="utf-8")
    return path


@pytest.fixture
def store(tmp_path):
    """Where versions are kept (outside docs/, so they are never indexed)."""
    return tmp_path / "gdd_versions"


# ---------- save_version ----------

def test_first_save_is_v1_and_copies_the_file(gdd, store):
    assert save_version(gdd, "original", store) == 1
    assert read_version(gdd.name, 1, store) == TEXT


def test_numbers_go_up(gdd, store):
    save_version(gdd, "original", store)
    gdd.write_text(EDITED, encoding="utf-8")
    assert save_version(gdd, "after fix", store) == 2


def test_store_folder_is_created(gdd, tmp_path):
    deep = tmp_path / "a" / "b" / "versions"
    save_version(gdd, "", deep)
    assert (deep / gdd.name).is_dir()


def test_missing_file_raises(tmp_path, store):
    with pytest.raises(FileNotFoundError):
        save_version(tmp_path / "nope.md", "", store)


def test_snapshot_does_not_change_when_file_changes(gdd, store):
    save_version(gdd, "original", store)
    gdd.write_text(EDITED, encoding="utf-8")
    assert read_version(gdd.name, 1, store) == TEXT


def test_each_gdd_has_its_own_numbers(gdd, store, tmp_path):
    other = tmp_path / "docs" / "Neon_Noodle_Rush_GDD.md"
    other.write_text("# Noodles\n", encoding="utf-8")
    save_version(gdd, "", store)
    save_version(gdd, "", store)
    assert save_version(other, "", store) == 1


# ---------- list_versions ----------

def test_list_is_oldest_first_with_notes(gdd, store):
    save_version(gdd, "original", store)
    save_version(gdd, "Fix: audit #2, keep A", store)
    versions = list_versions(gdd.name, store)
    assert [v["n"] for v in versions] == [1, 2]
    assert [v["note"] for v in versions] == ["original", "Fix: audit #2, keep A"]


def test_list_has_a_time(gdd, store):
    save_version(gdd, "", store)
    assert list_versions(gdd.name, store)[0]["time"]   # non-empty string


def test_list_unknown_gdd_is_empty(store):
    assert list_versions("never_saved.md", store) == []


# ---------- read_version ----------

def test_read_missing_version_raises(gdd, store):
    save_version(gdd, "", store)
    with pytest.raises(ValueError):
        read_version(gdd.name, 5, store)


def test_unicode_round_trip(gdd, store):
    text = "Ione’s lantern 🏮 says “hello”.\n"
    gdd.write_text(text, encoding="utf-8")
    save_version(gdd, "", store)
    assert read_version(gdd.name, 1, store) == text


# ---------- restore_version ----------

def test_restore_puts_old_text_back(gdd, store):
    save_version(gdd, "original", store)
    gdd.write_text(EDITED, encoding="utf-8")
    message = restore_version(gdd, 1, store)
    assert gdd.read_text(encoding="utf-8") == TEXT
    assert "v1" in message


def test_restore_saves_current_text_first(gdd, store):
    save_version(gdd, "original", store)
    gdd.write_text(EDITED, encoding="utf-8")
    restore_version(gdd, 1, store)
    versions = list_versions(gdd.name, store)
    assert len(versions) == 2
    assert "restor" in versions[-1]["note"].lower()
    assert read_version(gdd.name, 2, store) == EDITED


def test_restore_can_be_undone(gdd, store):
    save_version(gdd, "original", store)
    gdd.write_text(EDITED, encoding="utf-8")
    restore_version(gdd, 1, store)          # back to TEXT; EDITED saved as v2
    restore_version(gdd, 2, store)          # undo the restore
    assert gdd.read_text(encoding="utf-8") == EDITED


def test_restore_missing_version_leaves_file_alone(gdd, store):
    save_version(gdd, "original", store)
    gdd.write_text(EDITED, encoding="utf-8")
    with pytest.raises(ValueError):
        restore_version(gdd, 9, store)
    assert gdd.read_text(encoding="utf-8") == EDITED
    assert len(list_versions(gdd.name, store)) == 1   # nothing saved on failure


def test_restore_keeps_windows_line_endings(gdd, store):
    gdd.write_bytes(b"# Lamp Room\r\nNeeds 3 keys.\r\n")
    save_version(gdd, "", store)
    gdd.write_bytes(b"changed\r\n")
    restore_version(gdd, 1, store)
    assert gdd.read_bytes() == b"# Lamp Room\r\nNeeds 3 keys.\r\n"


# ---------- diff_versions ----------

def test_diff_shows_removed_and_added_lines(gdd, store):
    save_version(gdd, "", store)
    gdd.write_text(EDITED, encoding="utf-8")
    save_version(gdd, "", store)
    diff = diff_versions(gdd.name, 1, 2, store)
    assert "-The Lamp Room requires 3 keys." in diff
    assert "+The Lamp Room requires 2 keys." in diff
    assert "-# Lamp Room" not in diff        # unchanged lines aren't marked


def test_diff_of_identical_versions_is_empty(gdd, store):
    save_version(gdd, "", store)
    save_version(gdd, "", store)
    assert diff_versions(gdd.name, 1, 2, store) == ""


def test_diff_missing_version_raises(gdd, store):
    save_version(gdd, "", store)
    with pytest.raises(ValueError):
        diff_versions(gdd.name, 1, 3, store)
