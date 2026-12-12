"""
Question log: remembers every question asked in the Chat tab.

Each entry stores when it was asked, the question, the answer, which GDD files were
cited, and whether the answer was found in the GDD at all. It is kept in a local
SQLite file (question_log.db, git-ignored) so it survives restarts, and it powers
the "Question log" tab.

SQLite is the store; JSON, Markdown and Word (.docx) are exports made on demand. The log is capped
at `max_rows` entries (oldest are deleted first), so the file never grows without limit.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path


class QuestionLog:
    """A small SQLite-backed log of questions and answers."""

    def __init__(self, path: str | Path = "question_log.db", max_rows: int = 500):
        """Open (or create) the log file at `path`, keeping at most `max_rows` entries."""
        self.max_rows = max_rows
        # check_same_thread=False: Gradio calls us from worker threads.
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS questions (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   asked_at TEXT NOT NULL,
                   question TEXT NOT NULL,
                   sources TEXT NOT NULL,      -- comma-separated file names
                   answered INTEGER NOT NULL   -- 0 if not found in the docs
               )"""
        )
        # Logs made by older versions have no answer column yet, so add it.
        columns = [row[1] for row in self.conn.execute("PRAGMA table_info(questions)")]
        if "answer" not in columns:
            self.conn.execute("ALTER TABLE questions ADD COLUMN answer TEXT NOT NULL DEFAULT ''")
        self.conn.commit()

    def record(self, question: str, sources: list[str], answered: bool, answer: str = "") -> None:
        """Save one question (and its answer), then trim the log to `max_rows` entries.

        sources:  file names of the GDD sections the answer cited (duplicates are merged).
        answered: False when the answer was "not in the GDD".
        """
        self.conn.execute(
            "INSERT INTO questions (asked_at, question, sources, answered, answer) VALUES (?, ?, ?, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), question,
             ", ".join(sorted(set(sources))), int(answered), answer),
        )
        # Keep only the newest max_rows entries.
        self.conn.execute(
            "DELETE FROM questions WHERE id NOT IN "
            "(SELECT id FROM questions ORDER BY id DESC LIMIT ?)", (self.max_rows,))
        self.conn.commit()

    def recent(self, n: int = 20) -> list[tuple[str, str, str, int]]:
        """The newest `n` entries as (asked_at, question, sources, answered) tuples, newest first."""
        return self.conn.execute(
            "SELECT asked_at, question, sources, answered FROM questions ORDER BY id DESC LIMIT ?",
            (n,),
        ).fetchall()

    def source_counts(self) -> list[tuple[str, int]]:
        """How often each GDD file was cited, most-cited first: [(file name, count), ...]."""
        counts: dict[str, int] = {}
        for (sources,) in self.conn.execute("SELECT sources FROM questions"):
            for s in filter(None, (x.strip() for x in sources.split(","))):
                counts[s] = counts.get(s, 0) + 1
        return sorted(counts.items(), key=lambda kv: kv[1], reverse=True)

    def entries(self) -> list[dict]:
        """Every entry, oldest first, as dicts (this is what the exports write).

        Each dict: {"asked_at", "question", "answer", "sources": [file names], "answered": bool}
        """
        rows = self.conn.execute(
            "SELECT asked_at, question, answer, sources, answered FROM questions ORDER BY id"
        ).fetchall()
        return [
            {"asked_at": t, "question": q, "answer": a,
             "sources": [s.strip() for s in src.split(",") if s.strip()],
             "answered": bool(ok)}
            for t, q, a, src, ok in rows
        ]

    def clear(self) -> None:
        """Delete the whole history."""
        self.conn.execute("DELETE FROM questions")
        self.conn.commit()

    def export_json(self, path) -> Path:
        """Write every entry (see entries()) to `path` as readable JSON; return the path."""
        path = Path(path)
        path.write_text(json.dumps(self.entries(), indent=2, ensure_ascii=False), encoding="utf-8")
        return path

    def export_markdown(self, path) -> Path:
        """Write every entry to `path` as Markdown (one ## heading per question, oldest first,
        then the date, the answer and its sources); return the path."""
        lines = ["# LoreKeeper Q&A log", ""]
        for e in self.entries():
            lines.append(f"## {e['question']}")
            lines.append(f"*{e['asked_at']}*")
            lines.append("")
            lines.append(e["answer"] or "_(no answer saved)_")
            lines.append("")
            if e["answered"]:
                lines.append("Sources: " + ", ".join(e["sources"]))
            else:
                lines.append("_Not found in the GDD_")
            lines.append("")
        path = Path(path)
        path.write_text("\n".join(lines), encoding="utf-8")
        return path

    def export_docx(self, path) -> Path:
        """Same content as export_markdown, as a Word file (python-docx)."""
        from docx import Document
        doc = Document()
        doc.add_heading("LoreKeeper Q&A log", 0)
        for e in self.entries():
            doc.add_heading(e["question"], 2)
            doc.add_paragraph().add_run(e["asked_at"]).italic = True
            doc.add_paragraph(plain(e["answer"]) or "(no answer saved)")
            if e["answered"]:
                doc.add_paragraph("Sources: " + ", ".join(e["sources"]))
            else:
                doc.add_paragraph("Not found in the GDD")
        path = Path(path)
        doc.save(path)
        return path


def plain(text: str) -> str:
    """Turn the model's Markdown into plain text for Word: bullets become •, bold markers go."""
    text = re.sub(r"^(\s*)[*-]\s+", r"\1• ", text or "", flags=re.M)
    return text.replace("**", "").replace("__", "")
