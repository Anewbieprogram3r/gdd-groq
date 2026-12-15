"""
Team suggestion inbox: teammates (or an AI agent through MCP) SUBMIT fixes; only the GDD owner
APPROVES them. Approving uses the same safe apply_edit and saves a version, so it can be undone.
If the GDD changed since a fix was suggested, approval fails safely (like a merge conflict).
"""
import sqlite3
from datetime import datetime
from pathlib import Path

from lorekeeper.edits import apply_edit
from lorekeeper.versions import list_versions, save_version

COLUMNS = ["id", "time", "author", "file", "before", "after", "reason", "status", "note", "version"]


class SuggestionBox:
    """Suggested GDD fixes in SQLite, each pending, approved, rejected or failed."""

    def __init__(self, path="suggestions.db", docs_root="docs", versions_dir="gdd_versions"):
        """Open (or create) the inbox; approved fixes are applied inside docs_root."""
        self.docs_root = Path(docs_root)
        self.versions_dir = versions_dir
        self.conn = sqlite3.connect(str(path), check_same_thread=False)   # Gradio uses threads
        self.conn.execute("""CREATE TABLE IF NOT EXISTS suggestions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT, author TEXT, file TEXT,
            before TEXT, after TEXT, reason TEXT, status TEXT DEFAULT 'pending',
            note TEXT DEFAULT '', version INTEGER)""")
        self.conn.commit()

    def submit(self, fix: dict, author: str) -> int:
        """Add a suggested fix ({file, before, after, reason}) and return its id. Never touches the GDD."""
        for key in ("file", "before", "after"):
            if not str(fix.get(key, "")).strip():
                raise ValueError(f"The suggestion has no {key}.")
        cur = self.conn.execute(
            "INSERT INTO suggestions (time, author, file, before, after, reason) VALUES (?, ?, ?, ?, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), author.strip() or "anonymous", fix["file"], fix["before"],
             fix["after"], fix.get("reason", "")))
        self.conn.commit()
        return cur.lastrowid

    def _rows(self, where_and_order, args=()):
        """Run a SELECT and return each row as a dict."""
        sql = f"SELECT {', '.join(COLUMNS)} FROM suggestions {where_and_order}"
        return [dict(zip(COLUMNS, row)) for row in self.conn.execute(sql, args)]

    def get(self, sid):
        """One suggestion as a dict, or None."""
        rows = self._rows("WHERE id = ?", (sid,))
        return rows[0] if rows else None

    def pending(self):
        """Suggestions waiting for the owner, oldest first."""
        return self._rows("WHERE status = 'pending' ORDER BY id")

    def history(self, limit=50):
        """Every suggestion, newest first."""
        return self._rows("ORDER BY id DESC LIMIT ?", (limit,))

    def _set(self, sid, status, note="", version=None):
        """Record a decision."""
        self.conn.execute("UPDATE suggestions SET status = ?, note = ?, version = ? WHERE id = ?",
                          (status, note, version, sid))
        self.conn.commit()

    def approve(self, sid) -> str:
        """Apply a pending suggestion to the GDD and save it as a new version."""
        s = self.get(sid)
        if not s or s["status"] != "pending":
            raise ValueError(f"Suggestion #{sid} isn't waiting for approval.")
        path = next(self.docs_root.rglob(s["file"]), None)
        if path is None:
            self._set(sid, "failed", f"{s['file']} not found")
            raise ValueError(f"{s['file']} not found.")
        if not list_versions(path.name, self.versions_dir):           # first edit: keep the original
            save_version(path, "Original", self.versions_dir)
        try:
            apply_edit(path, s["before"], s["after"], root=self.docs_root)
        except ValueError as exc:                                       # e.g. the GDD changed since
            self._set(sid, "failed", str(exc))
            raise
        n = save_version(path, f"Suggestion #{sid} by {s['author']}: {s['reason']}", self.versions_dir)
        self._set(sid, "approved", "", n)
        return f"Approved suggestion #{sid}. Saved as v{n}."

    def reject(self, sid, reason="") -> str:
        """Turn a pending suggestion down, keeping the reason."""
        s = self.get(sid)
        if not s or s["status"] != "pending":
            raise ValueError(f"Suggestion #{sid} isn't waiting for approval.")
        self._set(sid, "rejected", reason)
        return f"Rejected suggestion #{sid}."