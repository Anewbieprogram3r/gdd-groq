"""
Tests for the Word export of the Q&A log (lorekeeper/question_log.py).

New in QuestionLog:
    export_docx(path) -> Path

Same content and order as export_markdown, but as a real .docx (python-docx):
    - a title at the top that mentions LoreKeeper
    - one "Heading 2" paragraph per question, oldest first
    - the date, the saved answer, then "Sources: a.md, b.md" (sorted, as saved)
      (or "Not found in the GDD" when the question wasn't answered)
"""

from docx import Document

from lorekeeper.question_log import QuestionLog


def make_log(tmp_path):
    log = QuestionLog(tmp_path / "log.db")
    log.record("What does Nancie drop?", ["gdd.md", "audio.md"], True, answer="Key #2 [1]")
    log.record("Can Ming fly?", [], False, answer="I couldn't find this in the design document.")
    return log


def all_text(path) -> str:
    return "\n".join(p.text for p in Document(str(path)).paragraphs)


def test_returns_the_path_and_writes_a_real_docx(tmp_path):
    out = make_log(tmp_path).export_docx(tmp_path / "qa.docx")
    assert out == tmp_path / "qa.docx"
    assert out.exists()
    Document(str(out))  # raises if it isn't a valid Word file


def test_accepts_a_string_path(tmp_path):
    out = make_log(tmp_path).export_docx(str(tmp_path / "qa.docx"))
    assert out.exists()


def test_title_mentions_lorekeeper(tmp_path):
    doc = Document(str(make_log(tmp_path).export_docx(tmp_path / "qa.docx")))
    first = next(p for p in doc.paragraphs if p.text.strip())
    assert "LoreKeeper" in first.text


def test_each_question_is_a_heading_2_oldest_first(tmp_path):
    doc = Document(str(make_log(tmp_path).export_docx(tmp_path / "qa.docx")))
    headings = [p.text for p in doc.paragraphs if p.style.name == "Heading 2"]
    assert headings == ["What does Nancie drop?", "Can Ming fly?"]


def test_answers_and_sources_are_included(tmp_path):
    text = all_text(make_log(tmp_path).export_docx(tmp_path / "qa.docx"))
    assert "Key #2 [1]" in text
    assert "Sources: audio.md, gdd.md" in text   # saved sorted


def test_unanswered_question_is_marked(tmp_path):
    text = all_text(make_log(tmp_path).export_docx(tmp_path / "qa.docx"))
    assert "Not found in the GDD" in text


def test_empty_log_still_exports(tmp_path):
    log = QuestionLog(tmp_path / "empty.db")
    doc = Document(str(log.export_docx(tmp_path / "e.docx")))
    assert "LoreKeeper" in "\n".join(p.text for p in doc.paragraphs)
    assert not [p for p in doc.paragraphs if p.style.name == "Heading 2"]


def test_markdown_in_answers_is_cleaned_up(tmp_path):
    log = QuestionLog(tmp_path / "md.db")
    log.record("Enemies?", ["gdd.md"], True, answer="**Ghosts**\n*   **Nancie:** miniboss [1]\n- Owner")
    text = all_text(log.export_docx(tmp_path / "md.docx"))
    assert "**" not in text
    assert "• Nancie: miniboss [1]" in text
    assert "• Owner" in text
