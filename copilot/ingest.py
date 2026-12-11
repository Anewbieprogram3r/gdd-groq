"""
Load course material from docs/ and split it into citable chunks.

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


def load_markdown(path: Path) -> list[Chunk]:
    """Split on headings, ignoring '#' lines inside ``` code blocks."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    in_code = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
        if not in_code and re.match(r"^#{1,6} ", line):
            sections.append((line.lstrip("#").strip(), [line]))
        else:
            sections[-1][1].append(line)

    chunks = []
    for heading, lines in sections:
        for part in _split_by_size("\n".join(lines)):
            chunks.append(Chunk(part, path.name, heading[:80]))
    return chunks


def load_text(path: Path) -> list[Chunk]:
    return [Chunk(p, path.name, "") for p in _split_by_size(path.read_text(encoding="utf-8"))]


LOADERS = {".pdf": load_pdf, ".md": load_markdown, ".txt": load_text}


def load_docs(folder: str | Path = "docs") -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(Path(folder).iterdir()):
        loader = LOADERS.get(path.suffix.lower())
        if loader:
            chunks.extend(loader(path))
    return chunks


if __name__ == "__main__":
    all_chunks = load_docs()
    print(f"Loaded {len(all_chunks)} chunks")
    for c in all_chunks[:3]:
        print("-", c.citation, "|", c.text[:80].replace("\n", " "))
