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
    def __init__(self, path: str | Path = "study_log.db"):
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS questions (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   asked_at TEXT NOT NULL,
                   question TEXT NOT NULL,
                   sources TEXT NOT NULL,      -- comma-separated file names
                   answered INTEGER NOT NULL   -- 0 if not found in course material
               )"""
        )
        self.conn.commit()

    def record(self, question: str, sources: list[str], answered: bool) -> None:
        self.conn.execute(
            "INSERT INTO questions (asked_at, question, sources, answered) VALUES (?, ?, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), question,
             ", ".join(sorted(set(sources))), int(answered)),
        )
        self.conn.commit()

    def recent(self, n: int = 20) -> list[tuple[str, str, str, int]]:
        return self.conn.execute(
            "SELECT asked_at, question, sources, answered FROM questions ORDER BY id DESC LIMIT ?",
            (n,),
        ).fetchall()

    def source_counts(self) -> list[tuple[str, int]]:
        """How often each course file came up in your questions."""
        counts: dict[str, int] = {}
        for (sources,) in self.conn.execute("SELECT sources FROM questions"):
            for s in filter(None, (x.strip() for x in sources.split(","))):
                counts[s] = counts.get(s, 0) + 1
        return sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
