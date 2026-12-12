"""
Study log: remembers what the student asked and which material it came from.
Stored in a local SQLite file (study_log.db, git-ignored).
Step 3 will use this for "what are my weak topics?" and quizzes.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path


class StudyLog:
    def __init__(self, path: str | Path = "study_log.db", max_rows:int =500):
        self.max_rows = max_rows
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
        columns = [row[1] for row in self.conn.execute("PRAGMA table_info(questions)")]
        if "answer" not in columns:
            self.conn.execute("ALTER TABLE questions ADD COLUMN answer TEXT NOT NULL DEFAULT ''")
        self.conn.commit()

    def record(self, question: str, sources: list[str], answered: bool, answer: str="") -> None:
        self.conn.execute(
            "INSERT INTO questions (asked_at, question, sources, answered, answer) VALUES (?, ?, ?, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), question,
             ", ".join(sorted(set(sources))), int(answered), answer)
        )
        self.conn.execute(
            "DELETE FROM questions WHERE id NOT IN "
            "(SELECT id FROM questions ORDER BY id DESC LIMIT ?)", (self.max_rows,))
        self.conn.commit()

    def recent(self, n: int = 20) -> list[tuple[str, str, str, int]]:
        return self.conn.execute(
            "SELECT asked_at, question, sources, answered FROM questions ORDER BY id DESC LIMIT ?",
            (n,),
        ).fetchall()

    def source_counts(self) -> list[tuple[str, int]]:
        """How often each file came up in your questions."""
        counts: dict[str, int] = {}
        for (sources,) in self.conn.execute("SELECT sources FROM questions"):
            for s in filter(None, (x.strip() for x in sources.split(","))):
                counts[s] = counts.get(s, 0) + 1
        return sorted(counts.items(), key=lambda kv: kv[1], reverse=True)

    def entries(self)-> list[dict]:
        rows = self.conn.execute(
            "SELECT asked_at, question, answer, sources, answered FROM questions ORDER BY id"
        ).fetchall()
        return [
            {"asked_at":t, "question": q, "answer": a, 
             "sources": [s.strip() for s in src.split(",") if s.strip()], 
             "answered": bool(ok)}
             for t, q, a, src, ok in rows
            ]
    def clear(self)-> None:
        self.conn.execute("DELETE FROM questions")
        self.conn.commit()
    
        
