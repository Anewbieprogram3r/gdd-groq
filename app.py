"""
LoreKeeper - an AI assistant for a game design document (GDD).

Tabs:
- Chat:          ask about the GDD; answers come only from the GDD files in docs/ (RAG)
                 and cite the sections they used. Under the chat: download the saved
                 questions and answers (JSON / Markdown / Word) or clear them.
- Review:        audit a GDD file for contradictions and gaps, or check a new idea against
                 the GDD; then preview a fix and apply it. Every applied fix saves a new
                 version (v1 = original), which can be compared or restored. With a name
                 typed in, a fix can be sent as a suggestion instead of applied.
- Suggestions:   the GDD owner's inbox of fixes sent by teammates. Approve applies the fix and
                 saves a version; if the GDD changed since, approval fails safely (like a
                 merge conflict). Reject keeps a reason. History lists every decision.
- Documents:     upload more GDD files (.pdf, .md, .txt, .docx); they're searchable right away.
                 Clear uploads empties docs/uploads/ (the main GDD in docs/ is kept).
- New GDD:       pitch a new game; get a GDD draft (TBD where unknown), save it to the
                 knowledge base as Markdown or Word, or just download it.
- Question log:  recent questions, and which GDD files come up most.

Run:  python app.py                    (provider from .env, default Ollama)
      python app.py --provider groq    (or --provider ollama)
      python app.py --share            (public Gradio link so teammates can send suggestions)

This file is the UI and the glue. The real logic lives in the lorekeeper/ package,
which is plain Python and covered by the tests in tests/.
"""

import os
import re
import html
import sys
import tempfile
from pathlib import Path

import gradio as gr
from dotenv import load_dotenv
from openai import OpenAI

from lorekeeper.edits import apply_edit
from lorekeeper.ideas import check_idea, propose_fix
from lorekeeper.ingest import load_docs
from lorekeeper.question_log import QuestionLog
from lorekeeper.retriever import make_retriever
from lorekeeper.skeleton import make_skeleton, save_docx, save_skeleton, to_markdown
from lorekeeper.uploads import clear_uploads, save_uploads
from lorekeeper.audit import audit_gdd, fix_for_finding
from lorekeeper.versions import diff_versions, list_versions, restore_version, save_version
from lorekeeper.suggestions import SuggestionBox

# ---------- settings (from .env, with defaults) ----------

load_dotenv()

API_KEY = os.environ.get("GROQ_API_KEY")
PROVIDER = os.environ.get("PROVIDER", "ollama").lower()  # "ollama" or "groq"
if "--provider" in sys.argv:  # command line wins over .env
    PROVIDER = sys.argv[sys.argv.index("--provider") + 1].lower()
MODEL = os.environ.get("MODEL")  # optional override; default depends on provider
RETRIEVER = os.environ.get("RETRIEVER", "bm25")  # "bm25" or "embeddings"
TOP_K = 8            # chunks sent to the model per question
MAX_TOKENS = int(os.environ.get("MAX_TOKENS", 900))  # Groq free tier: 1000 output tokens/min
UPLOAD_DIR = "docs/uploads"
VERSIONS_DIR = "gdd_versions"   # v1, v2, ... of each GDD (git-ignored, outside docs/)
HISTORY_TURNS = 6    # recent chat messages the model sees
NOT_FOUND = "I couldn't find this in the design document."

SYSTEM_PROMPT = f"""You are LoreKeeper, an assistant for a game development team.
You answer questions about the team's game design document (GDD): story, characters,
mechanics, levels, UI and audio.

Answer using ONLY the numbered GDD excerpts provided with each question.
- Cite the excerpts you used with their numbers in square brackets, e.g. [1] or [2][4].
- If the excerpts do not contain the answer, start your reply with exactly:
  "{NOT_FOUND}"
  Then stop. Do not add general knowledge, guesses or suggestions.
- Be concise. Use short paragraphs or bullet points."""

suggestion_box = SuggestionBox("suggestions.db", "docs", VERSIONS_DIR)   # git-ignored by *.db

# ---------- model client and knowledge base (built once at start-up) ----------

def make_client():
    """Return (client, model) for the chosen provider. Both speak the OpenAI API format."""
    if PROVIDER == "ollama":
        client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
        return client, MODEL or "qwen2.5:3b"
    if PROVIDER == "groq":
        if not API_KEY:
            raise SystemExit("GROQ_API_KEY not found. Add it to .env or use PROVIDER=ollama.")
        client = OpenAI(base_url="https://api.groq.com/openai/v1", api_key=API_KEY)
        return client, MODEL or "qwen/qwen3.8-27b"
    raise SystemExit(f"Unknown PROVIDER '{PROVIDER}'. Use 'ollama' or 'groq'.")


client, MODEL = make_client()

chunks = load_docs("docs")
retriever = make_retriever(chunks, RETRIEVER)
question_log = QuestionLog()
print(f"Using {PROVIDER} ({MODEL}). Loaded {len(chunks)} chunks from docs/ using {RETRIEVER} retrieval")


# ---------- Chat tab ----------

def build_context(hits) -> str:
    """Number the retrieved chunks [1], [2], ... so the model can cite them."""
    return "\n\n".join(
        f"[{i}] Source: {chunk.citation}\n{chunk.text}" for i, (chunk, _) in enumerate(hits, 1)
    )


def build_messages(message: str, history: list[dict], context: str) -> list[dict]:
    """System prompt + the last few chat turns + this question with its GDD excerpts."""
    recent = [
        {"role": m["role"], "content": m["content"]}
        for m in history[-HISTORY_TURNS:]
        if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)
    ]
    user_turn = f"GDD excerpts:\n{context or '(no relevant excerpts found)'}\n\nQuestion: {message}"
    return [{"role": "system", "content": SYSTEM_PROMPT}, *recent,
            {"role": "user", "content": user_turn}]


def cited_numbers(answer: str, n_hits: int) -> list[int]:
    """Excerpt numbers the model cited, e.g. "[1][3]" -> [1, 3]. Falls back to all."""
    nums = sorted({int(x) for x in re.findall(r"\[(\d+)\]", answer) if 1 <= int(x) <= n_hits})
    return nums or list(range(1, n_hits + 1))


def format_sources(hits, numbers: list[int]) -> str:
    """The "Sources" list shown under an answer, for the excerpts it cited."""
    lines = [f"[{i}] {hits[i - 1][0].citation}" for i in numbers]
    return "\n\n---\n**Sources**\n" + "\n".join(lines) if lines else ""


def chat(message: str, history: list[dict]) -> str:
    """Answer one chat message: retrieve, ask the model, add sources, log the question."""
    hits = retriever.search(message, TOP_K)
    if not hits:
        question_log.record(message, [], False, NOT_FOUND)
        return NOT_FOUND
    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=build_messages(message, history, build_context(hits)),
            temperature=0.2,
            max_tokens=MAX_TOKENS,
        )
        answer = response.choices[0].message.content or ""
    except Exception as exc:  # show API errors in the chat instead of crashing
        return f"Sorry, the model call failed: {exc}"

    answered = bool(hits) and not answer.strip().startswith(NOT_FOUND)
    if not answered:
        answer = NOT_FOUND
        question_log.record(message, [], False, answer)
        return answer
    numbers = cited_numbers(answer, len(hits))
    question_log.record(message, [hits[i - 1][0].source for i in numbers], True, answer)
    return answer + format_sources(hits, numbers)


# ---------- Question log tab ----------

EXPORT_DIR = Path(tempfile.gettempdir())   # exports go to a temp folder, not the repo


def history_table():
    """Rows for the Question log table: when, question, files cited, found in GDD?"""
    rows = question_log.recent(30)
    return [[t, q, s or "-", "yes" if a else "no"] for t, q, s, a in rows]


def topics_table():
    """Rows for the "most asked-about files" table."""
    return [[s, n] for s, n in question_log.source_counts()]


def download_json():
    """Download JSON button: write the log and show it in the (hidden until now) file box."""
    path = question_log.export_json(EXPORT_DIR / "lorekeeper_qa.json")
    return gr.File(value=str(path), visible=True)


def download_markdown():
    """Download Markdown button."""
    path = question_log.export_markdown(EXPORT_DIR / "lorekeeper_qa.md")
    return gr.File(value=str(path), visible=True)


def download_docx():
    """Download Word button."""
    path = question_log.export_docx(EXPORT_DIR / "lorekeeper_qa.docx")
    return gr.File(value=str(path), visible=True)


def clear_history():
    """Clear history button: wipe the saved log (press Refresh on the Question log tab to see it empty)."""
    question_log.clear()
    return "🗑️ History cleared."


# ---------- Documents tab ----------

def add_documents(files):
    """Save uploads to docs/uploads/ and rebuild the search index so they're searchable now."""
    global chunks, retriever
    message = save_uploads(files, UPLOAD_DIR)
    chunks = load_docs("docs")
    retriever = make_retriever(chunks, RETRIEVER)
    return f"{message} Knowledge base now has {len(chunks)} chunks."

def clear_documents():
    """Clear uploads button: delete docs/uploads/ files and rebuild the index."""
    global chunks, retriever
    message = clear_uploads(UPLOAD_DIR)
    chunks = load_docs("docs")
    retriever = make_retriever(chunks, RETRIEVER)
    return f"🗑️ {message} Knowledge base now has {len(chunks)} chunks."


# ---------- Review tab: check a new idea ----------

def call_llm(messages):
    """The real model, in the shape lorekeeper/ideas.py expects: messages in, text out."""
    response = client.chat.completions.create(model=MODEL, messages=messages, temperature=0.2, max_tokens=MAX_TOKENS)
    return response.choices[0].message.content or ""


def run_check(idea):
    """Check idea button: lore verdict + design review as Markdown, plus the raw result
    (kept in a gr.State so Suggest fix can use it)."""
    if not idea.strip():
        return "Type an idea first.", None
    r = check_idea(idea, retriever, call_llm, TOP_K)
    if r["error"]:
        return f"⚠️ {r['error']}", None
    badge = {"consistent": "✅ Consistent", "conflicts": "❌ Conflicts",
             "unclear": "❔ Unclear"}[r["verdict"]]
    lines = [f"## {badge}", r["summary"]]
    for c in r["conflicts"]:
        lines.append(f"- **Idea:** {c['idea_says']}\n  **GDD:** {c['gdd_says']}  _({c['source']})_")
    if r["new_elements"]:
        lines.append("**New things this idea adds:** " + ", ".join(r["new_elements"]))

    d = r["design"]
    design_badge = {"accept": "✅ Accept", "revise": "✏️ Revise", "reject": "❌ Reject",
                    "unclear": "❔ No design verdict"}[d["decision"]]
    lines.append(f"### Design review: {design_badge}")
    for reason in d["reasons"]:
        lines.append(f"- {reason['reason']}  _({reason['source']})_")
    if d["revised_idea"]:
        lines.append(f"**Suggested revision:** {d['revised_idea']}")
    return "\n\n".join(lines), r


def suggest_fix(idea, r):
    """Suggest fix button: preview a GDD edit for the first conflict.

    Rejected ideas never change the GDD; for "revise" the fix follows the revised idea.
    """
    if not r or not r["conflicts"]:
        return "No conflicts to fix.", None
    if r["design"]["decision"] == "reject":
        return "This idea was rejected in the design review, so the GDD won't be changed for it.", None
    target = r["design"]["revised_idea"] or idea
    fix = propose_fix(target, r["conflicts"][0], chunks, call_llm)
    if fix["error"]:
        return f"⚠️ {fix['error']}", None
    preview = (f"**File:** {fix['file']}\n\n**Before:**\n> {fix['before']}\n\n"
               f"**After:**\n> {fix['after']}\n\n_{fix['reason']}_")
    return preview, fix


def apply_fix(fix):
    """Apply to GDD button: snapshot the GDD, write the previewed edit (via apply_edit's
    safety checks), save the result as a new version and rebuild the search index."""
    global chunks, retriever
    if not fix:
        return "Suggest a fix first."
    path = next(Path("docs").rglob(fix["file"]), None)
    if path is None:
        return f"⚠️ Couldn't find {fix['file']} in docs/."
    if not list_versions(path.name, VERSIONS_DIR):          # first edit ever: keep the original as v1
        save_version(path, "Original", VERSIONS_DIR)
    try:
        message = apply_edit(path, fix["before"], fix["after"], root="docs")
    except ValueError as exc:
        return f"⚠️ {exc}"
    n = save_version(path, "Fix: " + short(fix["reason"]), VERSIONS_DIR)   # the edited GDD
    chunks = load_docs("docs")
    retriever = make_retriever(chunks, RETRIEVER)
    return f"✅ {message} Saved as v{n}. Knowledge base reloaded ({len(chunks)} chunks)."

def gdd_files():
    """File names in the knowledge base, for the audit dropdown."""
    return sorted({c.source for c in chunks})


def run_audit(source):
    """Audit button: list contradictions inside one GDD, numbered, with both sections cited."""
    if not source:
        return "Pick a GDD first.", None
    r = audit_gdd(chunks, call_llm, source)
    if r["error"]:
        return f"⚠️ {r['error']}", None
    if not r["findings"]:
        return f"✅ {r['summary'] or 'No problems found.'}", r
    lines = [f"## ❌ {len(r['findings'])} problem(s) found", r["summary"]]
    for i, f in enumerate(r["findings"], 1):
        badge = "🔴 high" if f["severity"] == "high" else "🟡 low"
        lines.append(f"**{i}. {badge}**: {f['explanation']}\n"
                     f"- **A:** {f['a_says']}  _({f['a_source']})_\n"
                     f"- **B:** {f['b_says']}  _({f['b_source']})_")
    return "\n\n".join(lines), r


def suggest_audit_fix(audit, number, keep):
    """Suggest fix (audit): rewrite the losing side of finding #number. Reuses the idea-fix preview."""
    if not audit or not audit["findings"]:
        return "Run an audit first.", None
    if not number or not 1 <= int(number) <= len(audit["findings"]):
        return "Pick a finding number from the list.", None
    f = audit["findings"][int(number) - 1]
    fix = fix_for_finding(f, "a" if keep.startswith("Keep A") else "b", chunks, call_llm)
    if fix["error"]:
        return f"⚠️ {fix['error']}", None
    preview = (f"**File:** {fix['file']}\n\n**Before:**\n> {fix['before']}\n\n"
               f"**After:**\n> {fix['after']}\n\n_{fix['reason']}_")
    return preview, fix

# ---------- New GDD tab ----------

def generate_gdd(pitch, title):
    """Generate button: draft a new GDD from the pitch; show it and keep it in a gr.State."""
    skel = make_skeleton(pitch, call_llm, title)
    if skel["error"]:
        return f"⚠️ {skel['error']}", None
    return to_markdown(skel), skel


def save_gdd(skel, fmt):
    """Save as Markdown / Save as Word buttons: write docs/uploads/<Title>_GDD.<fmt>,
    rebuild the index so Chat can answer about it, and offer the saved file for download."""
    global chunks, retriever
    if not skel:
        return "Generate a GDD first.", gr.File(visible=False)
    path = save_skeleton(skel, UPLOAD_DIR, fmt)
    chunks = load_docs("docs")
    retriever = make_retriever(chunks, RETRIEVER)
    status = f"✅ Saved {path.name}. Ask about it in Chat ({len(chunks)} chunks)."
    return status, gr.File(value=str(path), visible=True)


def download_gdd_md(skel):
    """Download Markdown button for the new GDD."""
    if not skel:
        return gr.File(visible=False)
    path = EXPORT_DIR / "new_gdd.md"
    path.write_text(to_markdown(skel), encoding="utf-8")
    return gr.File(value=str(path), visible=True)


def download_gdd_docx(skel):
    """Download Word button for the new GDD."""
    if not skel:
        return gr.File(visible=False)
    return gr.File(value=str(save_docx(skel, EXPORT_DIR / "new_gdd.docx")), visible=True)

# ---------- Review tab: versions ----------

def short(text, limit=80):
    """Cut a long note to one readable line for the versions table."""
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def show_versions(name):
    """Show versions button: one row per version (Version, Time, Note), or a hint if there are none."""
    rows = [[f"v{v['n']}", v["time"].replace("T", " "), v["note"]]
            for v in list_versions(name, VERSIONS_DIR)] if name else []
    return rows or [["-", "-", "No versions yet. Apply a fix to save v1 (original) and v2 (fixed)."]]


def versions_after_fix(fix):
    """After Apply: switch the Versions section to the GDD that was just edited and show its versions."""
    if not fix:
        return gr.Dropdown(), gr.Dataframe()
    return gr.Dropdown(value=fix["file"]), show_versions(fix["file"])


DIFF_COLOURS = {"+": "#e6ffec", "-": "#ffebe9", "@": "#ddf4ff"}


def show_diff(name, a, b):
    """Show changes button: what changed between two versions, removed lines red, added lines green."""
    try:
        diff = diff_versions(name, int(a), int(b), VERSIONS_DIR)
    except (ValueError, TypeError) as exc:
        return f"⚠️ {exc}"
    if not diff:
        return "No changes between these versions."
    lines = []
    for line in diff.splitlines():
        colour = DIFF_COLOURS.get(line[:1], "transparent")
        if line.startswith(("+++", "---")):
            colour = "transparent"
        lines.append(f'<div style="background:{colour};white-space:pre-wrap">{html.escape(line) or "&nbsp;"}</div>')
    return '<div style="font-family:monospace;font-size:13px">' + "".join(lines) + "</div>"


def restore_gdd(name, n):
    """Restore button: put an old version back, then rebuild the search index."""
    global chunks, retriever
    if not name or not n:
        return "Pick a GDD and a version number first.", show_versions(name)
    path = next(Path("docs").rglob(name), None)
    if path is None:
        return f"⚠️ Couldn't find {name} in docs/.", show_versions(name)
    try:
        message = restore_version(path, int(n), VERSIONS_DIR)
    except ValueError as exc:
        return f"⚠️ {exc}", show_versions(name)
    chunks = load_docs("docs")
    retriever = make_retriever(chunks, RETRIEVER)
    return f"✅ {message}", show_versions(name)

# ---------- Suggestions tab ----------

def send_suggestion(fix, author):
    """Send as suggestion button: queue the previewed fix for the GDD owner instead of applying it."""
    if not fix:
        return "Suggest a fix first."
    sid = suggestion_box.submit(fix, author or "")
    return f"📨 Sent as suggestion #{sid}. The GDD owner can approve it in the Suggestions tab."


def suggestion_tables():
    """Rows for the pending list and the history list."""
    pending = [[s["id"], s["time"].replace("T", " "), s["author"], s["file"], s["before"], s["after"], s["reason"]]
               for s in suggestion_box.pending()]
    history = [[s["id"], s["author"], s["file"], s["status"], s["note"] or "-", f"v{s['version']}" if s["version"] else "-"]
               for s in suggestion_box.history()]
    return pending, history


def decide_suggestion(sid, approve, reason=""):
    """Approve or Reject button: apply (or turn down) suggestion #sid, then refresh both lists."""
    global chunks, retriever
    if not sid:
        return "Pick a suggestion number first.", *suggestion_tables()
    try:
        if approve:
            message = "✅ " + suggestion_box.approve(int(sid))
            chunks = load_docs("docs")
            retriever = make_retriever(chunks, RETRIEVER)
        else:
            message = "🚫 " + suggestion_box.reject(int(sid), reason or "")
    except ValueError as exc:
        message = f"⚠️ {exc}"
    return message, *suggestion_tables()

# ---------- the UI ----------

with gr.Blocks(title="LoreKeeper") as demo:
    gr.Markdown("# LoreKeeper\nAsk anything about the game design document. "
                "Answers come from the files in `docs/` and cite the section they used.")

    with gr.Tab("Chat"):
        gr.ChatInterface(
            fn=chat,
            examples=[
                "What is the core gameplay loop?",
                "Who are the main enemies and how do you beat them?",
                "How does the player progress through the levels?",
            ],
        )

        # Under the chat: export buttons and Clear history, one per line.
        with gr.Column():
            gr.Markdown("### Export saved questions and answers")
            json_btn = gr.Button("Download JSON", size="sm")
            md_btn = gr.Button("Download Markdown", size="sm")
            docx_btn = gr.Button("Download Word", size="sm")
            export_file = gr.File(label="Your export", visible=False, height=80)

            gr.Markdown("### Danger zone\n⚠️ **Clear history** permanently deletes every saved "
                        "question and answer. Download a copy first if you want to keep it.")
            clear_btn = gr.Button("Clear history", variant="stop", size="sm")
            clear_status = gr.Markdown()
        json_btn.click(download_json, outputs=export_file)
        md_btn.click(download_markdown, outputs=export_file)
        docx_btn.click(download_docx, outputs=export_file)
        clear_btn.click(clear_history, outputs=clear_status)

    with gr.Tab("Review"):
        author_box = gr.Textbox(label="Your name (shown on suggestions you send)")
        gr.Markdown("## Audit the GDD\nFind places where the GDD contradicts itself, then fix them safely.")
        audit_file = gr.Dropdown(choices=gdd_files(), label="GDD to audit",
                                 value=(gdd_files() or [None])[0])
        audit_btn = gr.Button("Audit GDD", variant="primary")
        audit_out = gr.Markdown()
        audit_state = gr.State()
        finding_no = gr.Number(label="Finding #", value=1, precision=0)
        keep_choice = gr.Radio(["Keep A (rewrite B)", "Keep B (rewrite A)"], value="Keep A (rewrite B)",
                               label="Which side is correct?")
        audit_fix_btn = gr.Button("Suggest fix")
        audit_fix_out = gr.Markdown()
        audit_fix_state = gr.State()
        audit_apply_btn = gr.Button("Apply to GDD", variant="stop")
        audit_send_btn = gr.Button("Send as suggestion instead")
        audit_apply_out = gr.Markdown()

        audit_btn.click(run_audit, inputs=audit_file, outputs=[audit_out, audit_state])
        audit_fix_btn.click(suggest_audit_fix, inputs=[audit_state, finding_no, keep_choice],
                            outputs=[audit_fix_out, audit_fix_state])
        audit_send_btn.click(send_suggestion, inputs=[audit_fix_state, author_box], outputs=audit_apply_out)

        gr.Markdown("---\n## Check a new idea")
        gr.Markdown("Pitch an idea. LoreKeeper checks it against the GDD for lore clashes, "
                    "then gives a quick design review (accept / revise / reject).")
        idea_box = gr.Textbox(label="Your idea", lines=3,
                              placeholder="e.g. Add a third key hidden in the attic that opens the Locked Room.")
        check_btn = gr.Button("Check idea")
        check_out = gr.Markdown()
        check_state = gr.State()
        fix_state = gr.State()
        fix_btn = gr.Button("Suggest fix for this idea")
        fix_out = gr.Markdown()
        apply_btn = gr.Button("Apply idea fix to GDD", variant="stop")
        apply_out = gr.Markdown()
        idea_send_btn = gr.Button("Send idea fix as suggestion")
        idea_send_btn.click(send_suggestion, inputs=[fix_state, author_box], outputs=apply_out)
        check_btn.click(run_check, inputs=idea_box, outputs=[check_out, check_state])
        fix_btn.click(suggest_fix, inputs=[idea_box, check_state], outputs=[fix_out, fix_state])
        gr.Markdown("---\n## Versions\nEvery applied fix saves a new version. Compare them or restore an old one.")
        ver_file = gr.Dropdown(choices=gdd_files(), label="GDD", value=(gdd_files() or [None])[0])
        ver_btn = gr.Button("Show versions")
        ver_table = gr.Dataframe(headers=["Version", "Time", "Note"], interactive=False, wrap=True)
        ver_a = gr.Number(label="Compare from version", value=1, precision=0)
        ver_b = gr.Number(label="to version", value=2, precision=0)
        diff_btn = gr.Button("Show changes")
        diff_out = gr.HTML()
        restore_no = gr.Number(label="Restore version", value=1, precision=0)
        restore_btn = gr.Button("Restore this version", variant="stop")
        restore_out = gr.Markdown()

        ver_btn.click(show_versions, inputs=ver_file, outputs=ver_table)
        diff_btn.click(show_diff, inputs=[ver_file, ver_a, ver_b], outputs=diff_out)
        restore_btn.click(restore_gdd, inputs=[ver_file, restore_no], outputs=[restore_out, ver_table])
        # After either Apply button, show the new version straight away.
        audit_apply_btn.click(apply_fix, inputs=audit_fix_state, outputs=audit_apply_out).then(
            versions_after_fix, inputs=audit_fix_state, outputs=[ver_file, ver_table])
        apply_btn.click(apply_fix, inputs=fix_state, outputs=apply_out).then(
            versions_after_fix, inputs=fix_state, outputs=[ver_file, ver_table])

    with gr.Tab("Suggestions"):
        gr.Markdown("Fixes your team (or an AI agent) sent instead of applying. Approving applies the fix safely "
                    "and saves a new version. If the GDD changed since, approval fails instead of overwriting.")
        refresh_sug = gr.Button("Refresh")
        pending_df = gr.Dataframe(headers=["#", "Time", "From", "GDD", "Before", "After", "Why"],
                                  interactive=False, wrap=True)
        sug_no = gr.Number(label="Suggestion #", precision=0)
        approve_btn = gr.Button("Approve and apply", variant="stop")
        reject_reason = gr.Textbox(label="Reason for rejecting (optional)")
        reject_btn = gr.Button("Reject")
        sug_status = gr.Markdown()
        gr.Markdown("### History")
        history_sug = gr.Dataframe(headers=["#", "From", "GDD", "Status", "Note", "Version"],
                                   interactive=False, wrap=True)

        refresh_sug.click(suggestion_tables, outputs=[pending_df, history_sug])
        approve_btn.click(lambda n: decide_suggestion(n, True), inputs=sug_no,
                          outputs=[sug_status, pending_df, history_sug])
        reject_btn.click(lambda n, r: decide_suggestion(n, False, r), inputs=[sug_no, reject_reason],
                         outputs=[sug_status, pending_df, history_sug])

    with gr.Tab("Documents"):
        gr.Markdown("Upload extra GDD files (.pdf, .md, .txt, .docx). They're added to the knowledge base right away.")
        upload_box = gr.File(file_count="multiple", file_types=[".pdf", ".md", ".txt", ".docx"])
        upload_btn = gr.Button("Add knowledge base", variant="primary")
        upload_status = gr.Markdown()
        upload_btn.click(add_documents, inputs=upload_box, outputs=upload_status)
        gr.Markdown("### Danger zone\n⚠️ **Clear uploads** permanently deletes every uploaded file "
                    "and every GDD saved from the New GDD tab. The main GDD in `docs/` is kept.")
        clear_up_btn = gr.Button("Clear uploads", variant="stop", size="sm")
        clear_up_btn.click(clear_documents, outputs=upload_status)

    with gr.Tab("New GDD"):
        gr.Markdown("Pitch a new game in a paragraph. LoreKeeper drafts a GDD with the standard "
                    "sections and marks anything the pitch doesn't cover as **TBD**.")
        pitch_box = gr.Textbox(label="Pitch", lines=4,
                                placeholder="e.g. A cozy game where you run a cat cafe on a floating island.")
        title_box = gr.Textbox(label="Title (optional)")
        gen_btn = gr.Button("Generate", variant="primary")
        gdd_preview = gr.Markdown()
        gdd_state = gr.State()
        gr.Markdown("### Save to knowledge base\nMarkdown can be fixed later in the Review tab; "
                    "Word can't. Both are searchable in Chat.")
        save_md_btn = gr.Button("Save as Markdown")
        save_docx_btn = gr.Button("Save as Word")
        save_status = gr.Markdown()
        gr.Markdown("### Or just download a copy")
        gdd_md_btn = gr.Button("Download Markdown", size="sm")
        gdd_docx_btn = gr.Button("Download Word", size="sm")
        gdd_file = gr.File(label="Your GDD", visible=False, height=80)

        gen_btn.click(generate_gdd, inputs=[pitch_box, title_box], outputs=[gdd_preview, gdd_state])
        save_md_btn.click(lambda s: save_gdd(s, "md"), inputs=gdd_state, outputs=[save_status, gdd_file])
        save_docx_btn.click(lambda s: save_gdd(s, "docx"), inputs=gdd_state, outputs=[save_status, gdd_file])
        gdd_md_btn.click(download_gdd_md, inputs=gdd_state, outputs=gdd_file)
        gdd_docx_btn.click(download_gdd_docx, inputs=gdd_state, outputs=gdd_file)

    with gr.Tab("Question log"):
        refresh = gr.Button("Refresh")
        history_df = gr.Dataframe(headers=["When", "Question", "Sections used", "Found in GDD?"],
                                  value=history_table, interactive=False, wrap=True)
        gr.Markdown("### Most asked-about files")
        topics_df = gr.Dataframe(headers=["GDD file", "Questions"], value=topics_table,
                                 interactive=False)

        refresh.click(lambda: (history_table(), topics_table()), outputs=[history_df, topics_df])


if __name__ == "__main__":
    demo.launch(share="--share" in sys.argv)   # --share: temporary public link for teammates
