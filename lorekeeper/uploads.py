import os, shutil
from .ingest import LOADERS

def save_uploads(files, upload_dir):
    """Copy supported files into upload_dir. Returns a status message."""
    if not files:
        return "No files selected."

    os.makedirs(upload_dir, exist_ok=True)
    added, skipped = [], []

    for file_path in files:
        name = os.path.basename(file_path)
        ext =  os.path.splitext(name)[1].lower()
        if ext not in LOADERS:
            skipped.append(name)
            continue
        shutil.copy(file_path,os.path.join(upload_dir,name))
        added.append(name)

    return f"Added: {', '.join(added) or 'none'}. Skipped: {', '.join(skipped) or 'none'}."