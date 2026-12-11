"""
Load documents from docs/ and split it into citable chunks.

- PDF slides: one chunk per page, so citations can say "Day5 slides, p.7".
- Markdown (lab notebooks): split by heading, then by size.
- Plain text: split by size.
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
    text: str
    source: str     # file name, e.g. "Day5_Integrated_AI_Local_AI.pdf"
    location: str   # "p.7" for PDFs, a heading for Markdown

    @property
    def citation(self) -> str:
        return f"{self.source} ({self.location})" if self.location else self.source


def _split_by_size(text: str) -> list[str]:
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


def load_pdf(path: Path) -> list[Chunk]:
    chunks = []
    for i, page in enumerate(PdfReader(str(path)).pages, start=1):
        text = (page.extract_text() or "").strip()
        for part in _split_by_size(text):
            chunks.append(Chunk(part, path.name, f"p.{i}"))
    return chunks

def _read_text(path: Path) -> str:
    """Read a text file as UTF-8, falling back to Windows cp1252 for older files."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="cp1252", errors="replace")

def load_markdown(path: Path) -> list[Chunk]:
    """Split on headings (ignoring '#' lines inside ``` code blocks).
    Each chunk's location is its heading path, e.g. "Levels > Level 04 Master Bedroom > Nancie"."""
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
    return [Chunk(p, path.name, "") for p in _split_by_size(_read_text(path))]

def load_docx(path:Path) -> list[Chunk]:
    from docx import Document
    sections =[("",[])]
    stack = []
    for para in Document(str(path)).paragraphs:
        text = para.text.strip()
        style = para.style.name
        if not text or style == "Title":
            continue
        if style.startswith("Heading"):
            try:
                 level = int(style.split()[-1])
            except ValueError: level =1
            stack = [(lv, t) for lv, t in stack if lv < level] + [(level, text)]
            path_str = " > ".join (t for lv, t in stack)
            sections.append((path_str,[text]))
            continue
        sections[-1][1].append(text)
    chunks = []
    for heading, lines in sections:
        if len(lines) <= 1 and heading:
            continue
        for part in _split_by_size ("\n".join(lines)):
            chunks.append(Chunk(part,path.name,heading))
    return chunks




LOADERS = {".pdf": load_pdf, ".md": load_markdown, ".txt": load_text, ".docx": load_docx}


def load_docs(folder: str | Path = "docs") -> list[Chunk]:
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
    all_chunks = load_docs()
    print(f"Loaded {len(all_chunks)} chunks")
    for c in all_chunks[:3]:
        print("-", c.citation, "|", c.text[:80].replace("\n", " "))
