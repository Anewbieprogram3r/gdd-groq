"""Skeleton maker: turn a one-paragraph pitch into a brand-new GDD.

make_skeleton() asks the model for a draft and forces it into the SECTIONS template
(anything the pitch doesn't cover becomes "TBD"). to_markdown() / save_docx() render it,
and save_skeleton() saves it into the knowledge base as Markdown or Word, never overwriting.
"""
import re
from pathlib import Path

from lorekeeper.ideas import parse_json

SECTIONS = ["Overview", "Story", "Characters", "Core Gameplay Loop", "Mechanics",
            "Enemies", "Levels", "UI", "Audio", "Art Style", "Scope"]

SKELETON_PROMPT = f"""You help a game designer start a new game design document (GDD).
Write a first draft from the pitch, using these sections in this order:
{", ".join(SECTIONS)}

Rules:
- Use only what the pitch says or clearly implies. If a section is unknown, write "TBD".
- Keep each section to 2-4 short bullet points.
- Reply with JSON only, in this shape:
{{"title": "game title", "sections": [{{"heading": "Overview", "content": "- point\\n- point"}}]}}"""


def to_markdown(skel) -> str:
    """The skeleton as Markdown: '# Title', then '## Heading' + content per section."""
    text = f"# {skel['title']}\n\n"
    for s in skel["sections"]:
        text += f"## {s['heading']}\n\n{s['content']}\n\n"
    return text


def save_skeleton(skel, folder="docs/uploads", fmt="md") -> Path:
    """Save as <Title>_GDD.md (or .docx with fmt="docx") in `folder`; never overwrite (adds _2, _3, ...).

    Markdown is the better choice for a GDD you'll keep working on: the Idea workshop can
    edit .md files but not .docx ones. Both are searchable in Chat.
    """
    if fmt not in ("md", "docx"):
        raise ValueError(f"Unknown format {fmt!r}; use 'md' or 'docx'.")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^A-Za-z0-9]+", "_", skel["title"]).strip("_") or "Untitled"
    path = folder / f"{slug}_GDD.{fmt}"
    n = 2
    while path.exists():
        path = folder / f"{slug}_GDD_{n}.{fmt}"
        n += 1
    if fmt == "docx":
        return save_docx(skel, path)
    path.write_text(to_markdown(skel), encoding="utf-8")
    return path


def save_docx(skel, path) -> Path:
    """The skeleton as a Word file: title, a Heading 2 per section, '- ' lines as bullets."""
    from docx import Document
    doc = Document()
    doc.add_heading(skel["title"], 0)                        # the game title
    for s in skel["sections"]:
        doc.add_heading(s["heading"], 2)                    # the section heading
        for line in s["content"].splitlines():
            line = line.strip()
            if not line:
                continue                           # skip blank lines
            if line.startswith("- "):
                doc.add_paragraph(line[2:], style="List Bullet")   # real Word bullet
            else:
                doc.add_paragraph(line)             # normal text, e.g. "TBD"
    path = Path(path)
    doc.save(path)
    return path


def make_skeleton(pitch, llm, title="") -> dict:
    """Ask the model for a GDD draft and force it into the SECTIONS template."""
    result = {"title": title.strip() or "Untitled Game", "sections": [], "error": ""}
    if not pitch.strip():
        result["error"] = "Type a pitch first."
        return result

    raw = llm([{"role": "system", "content": SKELETON_PROMPT},
               {"role": "user", "content": f"Pitch: {pitch}"}])
    try:
        data = parse_json(raw)
    except ValueError:
        result["error"] = "The model didn't return a usable draft. Try again."
        return result

    found = {}                                   # lower-case heading -> content
    for s in data.get("sections", []):
        content = s.get("content", "")
        if isinstance(content, list):            # ["a", "b"] -> "- a\n- b"
            content = "\n".join(f"- {item}" for item in content)
        found[str(s.get("heading", "")).strip().lower()] = str(content).strip()

    result["title"] = title.strip() or str(data.get("title", "")).strip() or "Untitled Game"
    result["sections"] = [{"heading": h, "content": found.get(h.lower()) or "TBD"}
                          for h in SECTIONS]
    return result