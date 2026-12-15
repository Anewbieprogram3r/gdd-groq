"""Tests for lorekeeper/suggestions.py: the team suggestion inbox.

Teammates (or an AI agent through MCP) SUBMIT fixes; only the GDD owner APPROVES them.
Approving uses the same safe apply_edit, and saves versions, so every change can be undone.

Everything runs in pytest's tmp_path: a fake docs/ folder, a fresh SQLite file and a version store.
"""
import pytest

from lorekeeper.suggestions import SuggestionBox
from lorekeeper.versions import list_versions, read_version

TEXT = "# Lamp Room\nThe Lamp Room requires 3 keys.\n"


@pytest.fixture
def docs(tmp_path):
    """A fake docs/ folder with one Markdown GDD."""
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "Lantern_Tide_GDD.md").write_text(TEXT, encoding="utf-8")
    return folder


@pytest.fixture
def box(tmp_path, docs):
    """An empty inbox that applies fixes inside docs/ and keeps versions in tmp_path."""
    return SuggestionBox(tmp_path / "suggestions.db", docs_root=docs, versions_dir=tmp_path / "versions")


def fix(before="requires 3 keys", after="requires 2 keys", reason="Shorter late game",
        file="Lantern_Tide_GDD.md"):
    """A suggested fix in the same shape propose_fix returns."""
    return {"file": file, "before": before, "after": after, "reason": reason}


# ---------- submit ----------

def test_submit_returns_increasing_ids(box):
    assert box.submit(fix(), "Alex") == 1
    assert box.submit(fix(), "Sam") == 2


def test_submitted_fix_is_pending_with_all_fields(box):
    box.submit(fix(), "Alex")
    s = box.pending()[0]
    assert s["id"] == 1 and s["status"] == "pending" and s["author"] == "Alex"
    assert (s["file"], s["before"], s["after"], s["reason"]) == (
        "Lantern_Tide_GDD.md", "requires 3 keys", "requires 2 keys", "Shorter late game")
    assert s["time"]


def test_pending_is_oldest_first(box):
    box.submit(fix(reason="first"), "A")
    box.submit(fix(reason="second"), "B")
    assert [s["reason"] for s in box.pending()] == ["first", "second"]


def test_blank_author_becomes_anonymous(box):
    box.submit(fix(), "   ")
    assert box.pending()[0]["author"] == "anonymous"


@pytest.mark.parametrize("missing", ["file", "before", "after"])
def test_submit_needs_file_before_and_after(box, missing):
    bad = fix()
    bad[missing] = ""
    with pytest.raises(ValueError):
        box.submit(bad, "Alex")
    assert box.pending() == []


def test_submit_does_not_touch_the_gdd(box, docs):
    box.submit(fix(), "Alex")
    assert (docs / "Lantern_Tide_GDD.md").read_text(encoding="utf-8") == TEXT


def test_get_unknown_id_is_none(box):
    assert box.get(42) is None


def test_inbox_survives_a_restart(tmp_path, docs, box):
    box.submit(fix(), "Alex")
    again = SuggestionBox(tmp_path / "suggestions.db", docs_root=docs, versions_dir=tmp_path / "versions")
    assert again.get(1)["author"] == "Alex"


# ---------- approve ----------

def test_approve_applies_the_edit(box, docs):
    box.submit(fix(), "Alex")
    message = box.approve(1)
    assert "requires 2 keys" in (docs / "Lantern_Tide_GDD.md").read_text(encoding="utf-8")
    assert "v2" in message


def test_approve_saves_original_and_new_version(box, tmp_path):
    box.submit(fix(), "Alex")
    box.approve(1)
    versions = list_versions("Lantern_Tide_GDD.md", tmp_path / "versions")
    assert [v["note"] for v in versions][0] == "Original"
    assert "#1" in versions[1]["note"] and "Alex" in versions[1]["note"]
    assert read_version("Lantern_Tide_GDD.md", 1, tmp_path / "versions") == TEXT


def test_approved_suggestion_leaves_pending_and_records_version(box):
    box.submit(fix(), "Alex")
    box.approve(1)
    assert box.pending() == []
    s = box.get(1)
    assert s["status"] == "approved" and s["version"] == 2


def test_cannot_approve_twice(box):
    box.submit(fix(), "Alex")
    box.approve(1)
    with pytest.raises(ValueError):
        box.approve(1)


def test_approve_unknown_id_raises(box):
    with pytest.raises(ValueError):
        box.approve(99)


def test_stale_suggestion_fails_safely(box, docs):
    """Two people suggest changes to the same text: the first approval wins, the second fails
    instead of overwriting (like a merge conflict)."""
    box.submit(fix(after="requires 2 keys"), "Alex")
    box.submit(fix(after="requires 4 keys"), "Sam")
    box.approve(1)
    with pytest.raises(ValueError):
        box.approve(2)
    assert "requires 2 keys" in (docs / "Lantern_Tide_GDD.md").read_text(encoding="utf-8")
    s = box.get(2)
    assert s["status"] == "failed" and s["note"]          # the reason is kept for the team to see


def test_missing_gdd_fails_safely(box):
    box.submit(fix(file="Nope_GDD.md"), "Alex")
    with pytest.raises(ValueError):
        box.approve(1)
    assert box.get(1)["status"] == "failed"


# ---------- reject ----------

def test_reject_keeps_gdd_and_records_reason(box, docs):
    box.submit(fix(), "Alex")
    box.reject(1, "We want 3 keys for pacing")
    s = box.get(1)
    assert s["status"] == "rejected" and s["note"] == "We want 3 keys for pacing"
    assert box.pending() == []
    assert (docs / "Lantern_Tide_GDD.md").read_text(encoding="utf-8") == TEXT


def test_cannot_reject_after_approving(box):
    box.submit(fix(), "Alex")
    box.approve(1)
    with pytest.raises(ValueError):
        box.reject(1, "too late")


# ---------- history ----------

def test_history_shows_every_status_newest_first(box):
    box.submit(fix(reason="one"), "A")
    box.submit(fix(reason="two", after="requires 5 keys"), "B")
    box.reject(1, "no")
    history = box.history()
    assert [s["id"] for s in history] == [2, 1]
    assert [s["status"] for s in history] == ["pending", "rejected"]
