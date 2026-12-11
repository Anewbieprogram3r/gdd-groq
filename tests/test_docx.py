"""
Tests for Word (.docx) support in lorekeeper/ingest.py.

The fixture tests/fixtures/sample_gdd.docx has this outline:
    Sample GDD            (Title)
    Enemies               (Heading 1)
        Fire Ghost        (Heading 2)
        Water Ghost       (Heading 2)
    Items                 (Heading 1)
"""

from pathlib import Path

from lorekeeper.ingest import LOADERS, load_docx
from lorekeeper.uploads import save_uploads

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE = FIXTURES / "sample_gdd.docx"


def find(chunks, text):
    """Return the first chunk whose text contains `text`."""
    return next(c for c in chunks if text in c.text)


def test_docx_is_a_supported_type():
    assert ".docx" in LOADERS


def test_loads_text_from_docx():
    chunks = load_docx(SAMPLE)

    assert chunks, "load_docx returned no chunks"
    assert all(c.source == "sample_gdd.docx" for c in chunks)
    assert find(chunks, "shoots fireballs")
    assert find(chunks, "golden ladle")


def test_bullet_points_are_included():
    assert find(load_docx(SAMPLE), "Appears in the kitchen")


def test_citation_uses_heading_path():
    chunks = load_docx(SAMPLE)

    assert find(chunks, "shoots fireballs").location == "Enemies > Fire Ghost"
    assert find(chunks, "leaves puddles").location == "Enemies > Water Ghost"
    assert find(chunks, "golden ladle").location == "Items"


def test_no_empty_chunks():
    assert all(c.text.strip() for c in load_docx(SAMPLE))


def test_docx_can_be_uploaded(tmp_path):
    msg = save_uploads([str(SAMPLE)], str(tmp_path))

    assert (tmp_path / "sample_gdd.docx").exists()
    assert "Added: sample_gdd.docx" in msg
