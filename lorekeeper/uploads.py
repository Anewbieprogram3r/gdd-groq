"""
Save files uploaded in the Documents tab into docs/uploads/ (git-ignored).

Only file types that ingest.py can read are kept; anything else is skipped and
reported back. app.py rebuilds the search index right after saving.
"""

import os
import shutil

from .ingest import LOADERS
from pathlib import Path


def save_uploads(files, upload_dir):
    """Copy supported files into `upload_dir` and return a status message.

    files: list of file paths from Gradio's File component (or None/empty).
    Returns "No files selected." or "Added: a.md, b.pdf. Skipped: c.csv."
    (with "none" for an empty list).
    """
    if not files:
        return "No files selected."

    os.makedirs(upload_dir, exist_ok=True)
    added, skipped = [], []

    for file_path in files:
        name = os.path.basename(file_path)
        ext = os.path.splitext(name)[1].lower()
        if ext not in LOADERS:
            skipped.append(name)
            continue
        shutil.copy(file_path, os.path.join(upload_dir, name))
        added.append(name)

    return f"Added: {', '.join(added) or 'none'}. Skipped: {', '.join(skipped) or 'none'}."

def clear_uploads(upload_dir):
    """Clear uploads button: delete every file in `upload_dir` (subfolders too),
    keep the folder itself, never touch anything outside it.
    Returns "Removed 2 file(s): a.md, b.docx." or "No uploads to clear."
    """
    folder = Path(upload_dir)
    if not folder.is_dir():                       # missing folder -> nothing to do
        return "No uploads to clear."
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    if not files:
        return "No uploads to clear."
    for p in files:
        p.unlink()                                # deletes one file
    names = ", ".join(p.name for p in files)
    return f"Removed {len(files)} file(s): {names}."
