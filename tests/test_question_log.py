"""
Tests for saving answers and exporting the Q&A log (lorekeeper/question_log.py).

New in QuestionLog:
    QuestionLog(path, max_rows=500)      # keeps only the newest max_rows entries
    record(question, sources, answered, answer="")
    entries() -> list[dict]             # oldest first:
        {"asked_at": str, "question": str, "answer": str, "sources": [str], "answered": bool}
    export_json(path) -> Path
    export_markdown(path) -> Path
    clear() -> None                      # delete all history

recent() and source_counts() keep working exactly as before (app.py uses them).
"""

import json
import sqlite3

from lorekeeper.question_log import QuestionLog


def make_log(tmp_path, **kwargs):
    return QuestionLog(tmp_path / "log.db", **kwargs)


# ---------- saving answers ----------

def test_answer_is_saved(tmp_path):
    log = make_log(tmp_path)
    log.record("What does Nancie drop?", ["gdd.md"], True, answer="Key #2 [1]")

    entry = log.entries()[0]
    assert entry["question"] == "What does Nancie drop?"
    assert entry["answer"] == "Key #2 [1]"
    assert entry["sources"] == ["gdd.md"]
    assert entry["answered"] is True
    assert entry["asked_at"]


def test_answer_is_optional(tmp_path):
    """Old calls without an answer still work (app.py's not-found path)."""
    log = make_log(tmp_path)
    log.record("Can Ming fly?", [], False)

    entry = log.entries()[0]
    assert entry["answer"] == ""
    assert entry["sources"] == []
    assert entry["answered"] is False


def test_entries_are_oldest_first(tmp_path):
    log = make_log(tmp_path)
    for q in ["first", "second", "third"]:
        log.record(q, [], True, answer=q.upper())
    assert [e["question"] for e in log.entries()] == ["first", "second", "third"]


def test_recent_still_returns_the_old_shape(tmp_path):
    log = make_log(tmp_path)
    log.record("q", ["gdd.md"], True, answer="a")
    asked_at, question, sources, answered = log.recent(5)[0]
    assert (question, sources, answered) == ("q", "gdd.md", 1)


def test_old_database_without_answer_column_is_upgraded(tmp_path):
    """A log made by an older version has no answer column. It must keep working."""
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE questions (
        id INTEGER PRIMARY KEY AUTOINCREMENT, asked_at TEXT NOT NULL,
        question TEXT NOT NULL, sources TEXT NOT NULL, answered INTEGER NOT NULL)""")
    conn.execute("INSERT INTO questions (asked_at, question, sources, answered) "
                 "VALUES ('2026-12-11T10:00:00', 'old question', 'gdd.md', 1)")
    conn.commit()
    conn.close()

    log = QuestionLog(path)
    log.record("new question", ["gdd.md"], True, answer="new answer")

    entries = log.entries()
    assert [e["question"] for e in entries] == ["old question", "new question"]
    assert entries[0]["answer"] == ""              # old rows have no answer
    assert entries[1]["answer"] == "new answer"


# ---------- size cap ----------

def test_max_rows_keeps_only_the_newest(tmp_path):
    log = make_log(tmp_path, max_rows=3)
    for i in range(5):
        log.record(f"q{i}", [], True, answer="a")
    assert [e["question"] for e in log.entries()] == ["q2", "q3", "q4"]


def test_clear_removes_everything(tmp_path):
    log = make_log(tmp_path)
    log.record("q", ["gdd.md"], True, answer="a")
    log.clear()
    assert log.entries() == []
    assert log.source_counts() == []


# ---------- exports ----------

def test_export_json(tmp_path):
    log = make_log(tmp_path)
    log.record("What does Nancie drop?", ["gdd.md"], True, answer="Key #2")
    out = log.export_json(tmp_path / "qa.json")

    data = json.loads(out.read_text(encoding="utf-8"))
    assert data == log.entries()


def test_export_json_keeps_unicode_readable(tmp_path):
    log = make_log(tmp_path)
    log.record("Owner’s wife?", [], True, answer="Nancie \U0001F47B")
    text = log.export_json(tmp_path / "qa.json").read_text(encoding="utf-8")
    assert "Owner’s wife?" in text            # not ’ escapes
    assert "\U0001F47B" in text


def test_export_markdown(tmp_path):
    log = make_log(tmp_path)
    log.record("What does Nancie drop?", ["gdd.md"], True, answer="Key #2 [1]")
    log.record("Can Ming fly?", [], False, answer="I couldn't find this in the design document.")
    md = log.export_markdown(tmp_path / "qa.md").read_text(encoding="utf-8")

    assert md.startswith("# ")
    assert "What does Nancie drop?" in md
    assert "Key #2 [1]" in md
    assert "gdd.md" in md
    assert md.index("What does Nancie drop?") < md.index("Can Ming fly?")   # oldest first
    assert "Not found in the GDD" in md


def test_exports_of_empty_log_still_work(tmp_path):
    log = make_log(tmp_path)
    assert json.loads(log.export_json(tmp_path / "e.json").read_text(encoding="utf-8")) == []
    assert log.export_markdown(tmp_path / "e.md").read_text(encoding="utf-8").startswith("# ")
