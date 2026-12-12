"""
Save files uploaded in the Documents tab into docs/uploads/ (git-ignored).

Only file types that ingest.py can read are kept; anything else is skipped and
reported back. app.py rebuilds the search index right after saving.
"""

import os
import shutil

from .ingest import LOADERS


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
