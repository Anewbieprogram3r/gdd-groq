"""
Tests for the skeleton maker (lorekeeper/skeleton.py): a one-paragraph pitch becomes a
brand-new GDD with the standard sections, saved as Markdown into the knowledge base.

The model is replaced by FakeLLM, so these run instantly without Ollama or Groq.

API:
    SECTIONS: list[str]          # the template, in order:
        Overview, Story, Characters, Core Gameplay Loop, Mechanics, Enemies,
        Levels, UI, Audio, Art Style, Scope

    make_skeleton(pitch, llm, title="") -> dict
        {"title": str, "sections": [{"heading": str, "content": str}], "error": str}
        - one model call that asks for JSON:
              {"title": "...", "sections": [{"heading": "...", "content": "..."}]}
        - always returns every SECTIONS heading, in template order
        - a section the model skipped (or left empty) gets content "TBD"
        - headings are matched case-insensitively; headings not in SECTIONS are dropped
        - content given as a list of strings becomes "- item" bullet lines
        - title: the user's title wins, else the model's, else "Untitled Game"
        - empty pitch -> error, no model call; bad JSON -> error, no crash

    to_markdown(skel) -> str
        "# Title" then "## Heading" + content for each section (what load_docs splits on)

    save_skeleton(skel, folder="docs/uploads") -> Path
        writes to_markdown(skel) to "<Safe_Title>_GDD.md" (creates the folder),
        never overwrites: adds _2, _3, ... instead
"""

import json

from lorekeeper.ingest import load_docs
from lorekeeper.skeleton import SECTIONS, make_skeleton, save_skeleton, to_markdown

PITCH = "A cozy game where you run a cat cafe on a floating island and befriend stray cats."


class FakeLLM:
    """Pretends to be the model: returns a canned reply and remembers what it was sent."""

    def __init__(self, reply):
        self.reply = reply if isinstance(reply, str) else json.dumps(reply)
        self.calls = []

    def __call__(self, messages):
        self.calls.append(messages)
        return self.reply


def reply(title="Cozy Cats", **sections):
    """Build a model reply. Pass sections as keyword args, e.g. Story="..."."""
    return {"title": title,
            "sections": [{"heading": h.replace("_", " "), "content": c} for h, c in sections.items()]}


def content_of(skel, heading):
    return next(s["content"] for s in skel["sections"] if s["heading"] == heading)


# ---------- make_skeleton ----------

def test_template_has_the_standard_sections():
    assert SECTIONS == ["Overview", "Story", "Characters", "Core Gameplay Loop", "Mechanics",
                        "Enemies", "Levels", "UI", "Audio", "Art Style", "Scope"]


def test_returns_every_section_in_template_order():
    llm = FakeLLM(reply(Scope="Small.", Overview="Cat cafe sim.", Story="You inherit a cafe."))
    skel = make_skeleton(PITCH, llm)
    assert skel["error"] == ""
    assert [s["heading"] for s in skel["sections"]] == SECTIONS
    assert content_of(skel, "Overview") == "Cat cafe sim."
    assert content_of(skel, "Scope") == "Small."


def test_missing_or_empty_sections_become_tbd():
    skel = make_skeleton(PITCH, FakeLLM(reply(Overview="Cat cafe sim.", Story="  ")))
    assert content_of(skel, "Story") == "TBD"
    assert content_of(skel, "Enemies") == "TBD"


def test_headings_match_case_insensitively_and_unknown_ones_are_dropped():
    skel = make_skeleton(PITCH, FakeLLM({"title": "X", "sections": [
        {"heading": "core gameplay loop", "content": "Brew, serve, befriend."},
        {"heading": "Monetisation", "content": "Loot boxes"}]}))
    assert content_of(skel, "Core Gameplay Loop") == "Brew, serve, befriend."
    assert "Monetisation" not in [s["heading"] for s in skel["sections"]]
    assert len(skel["sections"]) == len(SECTIONS)


def test_list_content_becomes_bullets():
    skel = make_skeleton(PITCH, FakeLLM(reply(Characters=["Mochi, a grumpy cat", "Ren, the owner"])))
    assert content_of(skel, "Characters") == "- Mochi, a grumpy cat\n- Ren, the owner"


def test_title_user_wins_then_model_then_default():
    assert make_skeleton(PITCH, FakeLLM(reply(title="Model Title")), title="My Title")["title"] == "My Title"
    assert make_skeleton(PITCH, FakeLLM(reply(title="Model Title")))["title"] == "Model Title"
    assert make_skeleton(PITCH, FakeLLM(reply(title="")))["title"] == "Untitled Game"


def test_prompt_contains_the_pitch_and_every_section():
    llm = FakeLLM(reply())
    make_skeleton(PITCH, llm)
    assert len(llm.calls) == 1
    sent = " ".join(m["content"] for m in llm.calls[0])
    assert PITCH in sent
    for heading in SECTIONS:
        assert heading in sent


def test_empty_pitch_gives_error_without_calling_the_model():
    llm = FakeLLM(reply())
    skel = make_skeleton("   ", llm)
    assert skel["error"]
    assert llm.calls == []


def test_bad_json_gives_error_not_crash():
    skel = make_skeleton(PITCH, FakeLLM("Sorry, I can't do that."))
    assert skel["error"]
    assert skel["sections"] == []


# ---------- to_markdown / save_skeleton ----------

def sample_skeleton(title="Cozy Cats"):
    return make_skeleton(PITCH, FakeLLM(reply(title=title, Overview="Cat cafe sim.",
                                               Enemies="None, it's cozy.")))


def test_markdown_has_title_and_section_headings():
    md = to_markdown(sample_skeleton())
    assert md.startswith("# Cozy Cats\n")
    for heading in SECTIONS:
        assert f"\n## {heading}\n" in md
    assert "Cat cafe sim." in md
    assert md.index("## Overview") < md.index("## Scope")


def test_saved_file_loads_into_the_knowledge_base(tmp_path):
    path = save_skeleton(sample_skeleton(), tmp_path)
    chunks = load_docs(tmp_path)
    assert {c.source for c in chunks} == {path.name}
    enemies = [c for c in chunks if "Enemies" in c.location]
    assert enemies and "None, it's cozy." in enemies[0].text


def test_filename_is_safe(tmp_path):
    path = save_skeleton(sample_skeleton(title="Cozy Cats: Island/Cafe!"), tmp_path)
    assert path.name == "Cozy_Cats_Island_Cafe_GDD.md"
    assert path.parent == tmp_path


def test_creates_the_folder(tmp_path):
    path = save_skeleton(sample_skeleton(), tmp_path / "new" / "uploads")
    assert path.exists()


def test_never_overwrites(tmp_path):
    first = save_skeleton(sample_skeleton(), tmp_path)
    first.write_text("my edits", encoding="utf-8")
    second = save_skeleton(sample_skeleton(), tmp_path)
    third = save_skeleton(sample_skeleton(), tmp_path)
    assert first.read_text(encoding="utf-8") == "my edits"
    assert second.name == "Cozy_Cats_GDD_2.md"
    assert third.name == "Cozy_Cats_GDD_3.md"


# ---------- save_docx (Download Word) ----------
#   save_docx(skel, path) -> Path
#   Title heading (level 0), one "Heading 2" per section in template order, then the content.
#   "- item" lines become Word bullets ("List Bullet" style) without the "- ".

from docx import Document

from lorekeeper.skeleton import save_docx


def test_docx_has_title_and_every_section_heading(tmp_path):
    path = save_docx(sample_skeleton(), tmp_path / "cozy.docx")
    assert path == tmp_path / "cozy.docx"
    doc = Document(str(path))
    assert doc.paragraphs[0].text == "Cozy Cats"
    assert [p.text for p in doc.paragraphs if p.style.name == "Heading 2"] == SECTIONS


def test_docx_dash_lines_become_bullets(tmp_path):
    skel = make_skeleton(PITCH, FakeLLM(reply(Characters=["Mochi, a grumpy cat", "Ren, the owner"])))
    doc = Document(str(save_docx(skel, tmp_path / "c.docx")))
    bullets = [p.text for p in doc.paragraphs if p.style.name == "List Bullet"]
    assert bullets == ["Mochi, a grumpy cat", "Ren, the owner"]


def test_docx_plain_content_and_tbd_are_normal_paragraphs(tmp_path):
    doc = Document(str(save_docx(sample_skeleton(), tmp_path / "c.docx")))
    normal = [p.text for p in doc.paragraphs if p.style.name == "Normal"]
    assert "Cat cafe sim." in normal
    assert "TBD" in normal


def test_docx_loads_into_the_knowledge_base(tmp_path):
    save_docx(sample_skeleton(), tmp_path / "Cozy_Cats_GDD.docx")
    chunks = load_docs(tmp_path)
    assert any("Enemies" in c.location and "None, it's cozy." in c.text for c in chunks)


# ---------- save_skeleton(..., fmt="docx") ----------
#   save_skeleton(skel, folder, fmt="md")   fmt is "md" (default) or "docx"
#   "docx" saves <Safe_Title>_GDD.docx via save_docx, with the same no-overwrite rule.

def test_save_skeleton_as_word(tmp_path):
    path = save_skeleton(sample_skeleton(), tmp_path, fmt="docx")
    assert path.name == "Cozy_Cats_GDD.docx"
    assert Document(str(path)).paragraphs[0].text == "Cozy Cats"
    chunks = load_docs(tmp_path)
    assert any("Enemies" in c.location for c in chunks)


def test_save_skeleton_as_word_never_overwrites(tmp_path):
    first = save_skeleton(sample_skeleton(), tmp_path, fmt="docx")
    second = save_skeleton(sample_skeleton(), tmp_path, fmt="docx")
    assert first.name == "Cozy_Cats_GDD.docx"
    assert second.name == "Cozy_Cats_GDD_2.docx"


def test_save_skeleton_default_is_still_markdown(tmp_path):
    assert save_skeleton(sample_skeleton(), tmp_path).suffix == ".md"


def test_save_skeleton_rejects_unknown_format(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        save_skeleton(sample_skeleton(), tmp_path, fmt="json")
