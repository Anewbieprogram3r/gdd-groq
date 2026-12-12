"""
Load GDD files from docs/ and split them into small, citable chunks.

Every chunk remembers where it came from (file name + location), so answers can
cite e.g. "Bloody_Good_Curry_GDD.md (Levels > Level 04 Master Bedroom > Nancie)".

- Markdown (.md): split by heading; the location is the heading path.
- Word (.docx):   split by Heading 1/2/3 styles; the location is the heading path.
- PDF (.pdf):     one chunk per page (split further if long); the location is "p.7".
- Text (.txt):    split by size only; no location.

Long sections are cut into pieces of at most CHUNK_CHARS, with a small overlap so a
sentence on a boundary isn't lost. One broken file is skipped, not fatal.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

CHUNK_CHARS = 1200   # max characters per chunk
OVERLAP_CHARS = 150  # carried over between size-based splits


@dataclass
class Chunk:
    """One searchable piece of a GDD."""

    text: str
    source: str     # file name, e.g. "Bloody_Good_Curry_GDD.md"
    location: str   # "p.7" for PDFs, a heading path for Markdown/Word, "" for text

    @property
    def citation(self) -> str:
        """How this chunk is cited in answers, e.g. "gdd.md (Levels > Nancie)"."""
        return f"{self.source} ({self.location})" if self.location else self.source


def _split_by_size(text: str) -> list[str]:
    """Cut text into pieces of at most CHUNK_CHARS, preferring paragraph/sentence breaks."""
    text = text.strip()
    if len(text) <= CHUNK_CHARS:
        return [text] if text else []
    parts, start = [], 0
    while start < len(text):
        end = min(start + CHUNK_CHARS, len(text))
        # try to cut at a paragraph or sentence boundary
        if end < len(text):
            cut = max(text.rfind("\n\n", start, end), text.rfind(". ", start, end))
            if cut > start + CHUNK_CHARS // 2:
                end = cut + 1
        parts.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - OVERLAP_CHARS, start + 1)
    return [p for p in parts if p]


def _read_text(path: Path) -> str:
    """Read a text file as UTF-8, falling back to Windows cp1252 for older files."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="cp1252", errors="replace")


def load_pdf(path: Path) -> list[Chunk]:
    """One chunk per PDF page (more if a page is long). Image-only pages give no text."""
    chunks = []
    for i, page in enumerate(PdfReader(str(path)).pages, start=1):
        text = (page.extract_text() or "").strip()
        for part in _split_by_size(text):
            chunks.append(Chunk(part, path.name, f"p.{i}"))
    return chunks


def load_markdown(path: Path) -> list[Chunk]:
    """Split on headings (ignoring '#' lines inside ``` code blocks).

    Each chunk's location is its heading path, e.g. "Levels > Level 04 Master Bedroom > Nancie".
    The single '#' heading is treated as the document title and left out of the path.
    """
    sections: list[tuple[str, list[str]]] = [("", [])]
    stack: list[tuple[int, str]] = []   # (level, heading) of the current heading path
    in_code = False
    for line in _read_text(path).splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
        m = None if in_code else re.match(r"^(#{1,6}) (.+)", line)
        if m:
            level, title = len(m.group(1)), m.group(2).strip().rstrip(":")
            stack = [(lv, t) for lv, t in stack if lv < level] + [(level, title)]
            path_str = " > ".join(t for lv, t in stack if lv > 1)  # skip the document title
            sections.append((path_str or title, [line]))
        else:
            sections[-1][1].append(line)

    chunks = []
    for heading, lines in sections:
        for part in _split_by_size("\n".join(lines)):
            chunks.append(Chunk(part, path.name, heading[:100]))
    return chunks


def load_text(path: Path) -> list[Chunk]:
    """Plain text has no structure, so split by size only."""
    return [Chunk(p, path.name, "") for p in _split_by_size(_read_text(path))]


def load_docx(path: Path) -> list[Chunk]:
    """Split a Word document on its Heading styles ("Heading 1", "Heading 2", ...).

    The "Title" paragraph is skipped, a style called just "Heading" counts as level 1,
    and headings with no text under them are dropped.
    """
    from docx import Document  # imported here so the app still starts without python-docx

    sections = [("", [])]
    stack = []   # (level, heading) of the current heading path
    for para in Document(str(path)).paragraphs:
        text = para.text.strip()
        style = para.style.name
        if not text or style == "Title":
            continue
        if style.startswith("Heading"):
            try:
                level = int(style.split()[-1])
            except ValueError:   # a style named just "Heading"
                level = 1
            stack = [(lv, t) for lv, t in stack if lv < level] + [(level, text)]
            path_str = " > ".join(t for lv, t in stack)
            sections.append((path_str, [text]))
            continue
        sections[-1][1].append(text)

    chunks = []
    for heading, lines in sections:
        if len(lines) <= 1 and heading:   # a heading with nothing under it
            continue
        for part in _split_by_size("\n".join(lines)):
            chunks.append(Chunk(part, path.name, heading))
    return chunks


# File extension -> loader. Also used by uploads.py to decide which files are allowed.
LOADERS = {".pdf": load_pdf, ".md": load_markdown, ".txt": load_text, ".docx": load_docx}


def load_docs(folder: str | Path = "docs") -> list[Chunk]:
    """Load every supported file under `folder` (including subfolders like docs/uploads/).

    A file that fails to load is skipped with a printed warning, so one bad upload
    can't take down the whole knowledge base.
    """
    chunks: list[Chunk] = []
    for path in sorted(Path(folder).rglob("*")):
        loader = LOADERS.get(path.suffix.lower())
        if loader:
            try:
                chunks.extend(loader(path))
            except Exception as exc:
                print(f"Skipped {path.name}: {exc}")
    return chunks


if __name__ == "__main__":
    # Quick check: python -m lorekeeper.ingest
    all_chunks = load_docs()
    print(f"Loaded {len(all_chunks)} chunks")
    for c in all_chunks[:3]:
        print("-", c.citation, "|", c.text[:80].replace("\n", " "))
