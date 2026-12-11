"""
Edge-case tests for lorekeeper/ingest.py: documents that are messy, unformatted,
empty or unusual. Real GDDs are rarely tidy, so LoreKeeper must not crash on them.

All test documents are generated inside each test (in pytest's tmp_path),
so there are no extra fixture files to maintain.
"""

from pathlib import Path

from docx import Document
from pypdf import PdfWriter

from lorekeeper.ingest import (
    CHUNK_CHARS, Chunk, load_docs, load_docx, load_markdown, load_pdf, load_text,
)


# ---------- helpers ----------

def write(path: Path, text: str, encoding: str = "utf-8") -> Path:
    path.write_text(text, encoding=encoding)
    return path


def make_docx(path: Path, paragraphs: list[tuple[str, str]]) -> Path:
    """paragraphs = [(style, text), ...] e.g. ("Heading 1", "Enemies")."""
    doc = Document()
    for style, text in paragraphs:
        doc.add_paragraph(text, style=style)
    doc.save(str(path))
    return path


def all_text(chunks: list[Chunk]) -> str:
    return "\n".join(c.text for c in chunks)


# ---------- Markdown without proper formatting ----------

def test_markdown_with_no_headings_still_loads(tmp_path):
    md = write(tmp_path / "plain.md", "Ming runs a curry stall.\n\nHei Bang is his rival.\n")
    chunks = load_markdown(md)

    assert "Hei Bang is his rival" in all_text(chunks)
    assert all(c.source == "plain.md" for c in chunks)


def test_markdown_without_headings_cites_just_the_file(tmp_path):
    md = write(tmp_path / "plain.md", "No headings here at all.\n")
    chunk = load_markdown(md)[0]

    assert chunk.citation == "plain.md"


def test_hash_without_space_is_not_a_heading(tmp_path):
    md = write(tmp_path / "tags.md", "#todo fix the boss\n\nThe boss has 500 HP.\n")
    chunks = load_markdown(md)

    assert all(c.location == "" for c in chunks)
    assert "500 HP" in all_text(chunks)


def test_hash_inside_code_block_is_not_a_heading(tmp_path):
    md = write(tmp_path / "code.md", "# Combat\n\n```python\n# not a heading\nhp = 10\n```\n")
    chunks = load_markdown(md)

    assert {c.location for c in chunks} == {"Combat"}


def test_skipped_heading_levels_do_not_crash(tmp_path):
    """## then #### (no ###). Note: a single # is treated as the document title and left out of the path."""
    md = write(tmp_path / "jumpy.md", "## Levels\n\n#### Bathroom\n\nKey #1 is here.\n")
    chunk = next(c for c in load_markdown(md) if "Key #1" in c.text)

    assert chunk.location == "Levels > Bathroom"


def test_text_before_first_heading_is_kept(tmp_path):
    md = write(tmp_path / "intro.md", "Draft v3, do not share.\n\n# Story\n\nMing wants the recipe.\n")
    text = all_text(load_markdown(md))

    assert "Draft v3" in text
    assert "Ming wants the recipe" in text


# ---------- Word documents without proper formatting ----------

def test_docx_with_no_heading_styles(tmp_path):
    """Lots of people write GDDs with only Normal text (maybe bold) and no real headings."""
    docx = make_docx(tmp_path / "flat.docx", [
        ("Normal", "ENEMIES"),
        ("Normal", "The Fire Ghost is weak to water."),
        ("Normal", "ITEMS"),
        ("Normal", "The golden ladle doubles melee damage."),
    ])
    chunks = load_docx(docx)

    assert "Fire Ghost is weak to water" in all_text(chunks)
    assert "golden ladle" in all_text(chunks)
    assert all(c.citation == "flat.docx" for c in chunks)


def test_docx_with_only_headings_gives_no_chunks(tmp_path):
    docx = make_docx(tmp_path / "outline.docx", [("Heading 1", "Enemies"), ("Heading 2", "Fire Ghost")])

    assert load_docx(docx) == []


def test_docx_heading_style_without_number_does_not_crash(tmp_path):
    """Some templates have a style literally called "Heading" (no level number)."""
    doc = Document()
    doc.styles.add_style("Heading", 1)            # 1 = paragraph style
    doc.add_paragraph("Enemies", style="Heading")
    doc.add_paragraph("The Fire Ghost is weak to water.")
    doc.save(str(tmp_path / "odd.docx"))

    chunks = load_docx(tmp_path / "odd.docx")
    assert "weak to water" in all_text(chunks)


def test_docx_body_text_before_first_heading_is_kept(tmp_path):
    docx = make_docx(tmp_path / "pre.docx", [
        ("Normal", "Confidential draft."),
        ("Heading 1", "Story"),
        ("Normal", "Ming wants the recipe."),
    ])
    text = all_text(load_docx(docx))

    assert "Confidential draft" in text
    assert "Ming wants the recipe" in text


def test_empty_docx(tmp_path):
    Document().save(str(tmp_path / "empty.docx"))

    assert load_docx(tmp_path / "empty.docx") == []


# ---------- Plain text and size splitting ----------

def test_empty_text_file(tmp_path):
    assert load_text(write(tmp_path / "empty.txt", "")) == []


def test_whitespace_only_text_file(tmp_path):
    assert load_text(write(tmp_path / "blank.txt", "   \n\n\t  \n")) == []


def test_windows_line_endings(tmp_path):
    txt = tmp_path / "crlf.txt"
    txt.write_bytes(b"Line one.\r\n\r\nNancie drops Key #2.\r\n")

    assert "Nancie drops Key #2" in all_text(load_text(txt))


def test_non_utf8_text_file_does_not_crash(tmp_path):
    """Files saved by old Windows editors are often cp1252, not UTF-8."""
    txt = write(tmp_path / "legacy.txt", "Café boss – weak to garlic.", encoding="cp1252")
    chunks = load_text(txt)

    assert "weak to garlic" in all_text(chunks)


def test_one_giant_paragraph_is_split_into_chunks(tmp_path):
    """No newlines, no full stops: the splitter must still cut it up."""
    txt = write(tmp_path / "wall.txt", "ghost " * 1000)      # 6,000 characters
    chunks = load_text(txt)

    assert len(chunks) > 1
    assert all(len(c.text) <= CHUNK_CHARS for c in chunks)


# ---------- PDF ----------

def test_pdf_with_no_text_layer(tmp_path):
    """Image-only pages (art, scans) have no extractable text: skip them, don't crash."""
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with open(tmp_path / "art.pdf", "wb") as f:
        writer.write(f)

    assert load_pdf(tmp_path / "art.pdf") == []


# ---------- load_docs: the whole folder ----------

def test_load_docs_skips_unsupported_and_reads_subfolders(tmp_path):
    write(tmp_path / "a.md", "# A\n\nAlpha text.\n")
    write(tmp_path / "notes.csv", "name,hp\nghost,10\n")
    (tmp_path / "uploads").mkdir()
    write(tmp_path / "uploads" / "b.txt", "Bravo text.")

    sources = {c.source for c in load_docs(tmp_path)}
    assert sources == {"a.md", "b.txt"}


def test_load_docs_on_empty_folder(tmp_path):
    assert load_docs(tmp_path) == []


def test_one_broken_file_does_not_stop_the_rest(tmp_path):
    """A corrupt upload must not take down the whole knowledge base."""
    write(tmp_path / "good.md", "# Good\n\nStill here.\n")
    (tmp_path / "broken.docx").write_bytes(b"this is not really a docx file")

    chunks = load_docs(tmp_path)
    assert "Still here" in all_text(chunks)
