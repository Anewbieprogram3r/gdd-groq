"""
LoreKeeper MCP server: lets an AI agent look at GDDs and SUGGEST fixes, never apply them.

Run:   python mcp_server.py                         (stdio; provider from .env)
Test:  mcp dev mcp_server.py                        (opens MCP Inspector)

Least privilege: the only tool that writes anything is submit_suggestion, which puts a fix
in the owner's inbox (the Suggestions tab). Approving it stays a human click in the app.
Every tool returns a dict; problems come back as {"error": True, "message": ...}, never a crash.
Logs go to stderr, because stdout carries the MCP messages.
"""
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from lorekeeper.audit import audit_gdd as run_audit, fix_for_finding
from lorekeeper.ideas import check_idea as run_check
from lorekeeper.ingest import load_docs
from lorekeeper.llm import make_client, make_llm, settings_from_env
from lorekeeper.retriever import make_retriever
from lorekeeper.suggestions import SuggestionBox
from lorekeeper import versions
import rank_bm25 

load_dotenv()
logging.basicConfig(stream=sys.stderr, level=logging.INFO)
log = logging.getLogger("lorekeeper-mcp")

DOCS_DIR = "docs"
VERSIONS_DIR = "gdd_versions"
SUGGESTIONS_DB = "suggestions.db"

mcp = FastMCP("lorekeeper")
_llm = None


def get_llm():
    """Build the model once (Ollama or Groq, from .env / --provider). Raises ValueError on bad settings."""
    global _llm
    if _llm is None:
        s = settings_from_env(sys.argv)
        client, model = make_client(s["provider"], s["api_key"], s["model"])
        _llm = make_llm(client, model, s["max_tokens"])
    return _llm


def fail(message):
    """The error shape every tool returns instead of raising."""
    log.warning(message)
    return {"error": True, "message": str(message)}


def knowledge_base():
    """Load the GDDs fresh on every call, so edits made in the app are seen at once."""
    return load_docs(DOCS_DIR)


@mcp.tool()
def list_gdds() -> dict:
    """List the GDD files LoreKeeper knows about. Call this first to get exact file names."""
    return {"gdds": sorted ({c.source for c in knowledge_base()})}


@mcp.tool()
def search_gdd(query: str, k: int = 5) -> dict:
    """Search all GDDs for a question or keywords; returns the best sections with citations."""
    if not query.strip():
        return fail("Give me search query.")
    k = max(1, min(int(k), 10))
    hits = make_retriever(knowledge_base()).search(query, k)
    return {"results": [{"citation": c.citation, "text": c.text} for c, hit in hits]}


@mcp.resource("gdd://{name}")
def read_gdd(name: str) -> str:
    """The full text of one GDD file in docs/ (Markdown or text)."""
    root = Path(DOCS_DIR).resolve()
    for path in root.rglob("*"):
        if path.is_file() and path.name == name:
            return path.read_text(encoding="utf-8", errors="replace")
    return f"GDD '{name}' not found. Use list_gdds for the exact names."


@mcp.tool()
def audit_gdd(gdd: str) -> dict:
    """Audit one GDD for contradictions and gaps between its own sections. Read-only."""
    chunks = knowledge_base()
    if gdd not in {c.source for c in chunks}:
        return fail(f"No GDD named '{gdd}'. Use list_gdds.")
    try:
        r = run_audit(chunks, get_llm(), gdd)
    except ValueError as exc:                 # bad PROVIDER or missing GROQ_API_KEY
        return fail(exc)
    if r["error"]:
        return fail(r["error"])
    return {"summary": r["summary"], "findings": r["findings"]}


@mcp.tool()
def suggest_fix(finding: dict, keep: str) -> dict:
    """Preview a fix for one audit finding. keep="a" means side A is right (rewrite B), "b" the reverse. Changes nothing."""
    # TODO 1: keep not "a"/"b" -> fail('keep must be "a" or "b".')
    # TODO 2: finding must have a_says, a_source, b_says, b_source
    #         else fail("Pass a finding exactly as audit_gdd returned it.")
    # TODO 3: r = fix_for_finding(finding, keep, knowledge_base(), get_llm())  (same try/except as audit)
    # TODO 4: r["error"] -> fail; else return only file, before, after, reason
    if keep not in ("a", "b"):
        return fail('keep must be "a" or "b".')
    needed = ["a_says", "a_source", "b_says", "b_source"]
    if not all(key in finding for key in needed):
        return fail("Pass a finding exactly as audit_gdd returned it.")
    try:
        r = fix_for_finding(finding, keep, knowledge_base(), get_llm())
    except ValueError as exc:
        return fail(exc)
    if r["error"]:
        return fail(r["error"])
    return {k: r[k] for k in ("file", "before", "after", "reason")}


@mcp.tool()
def check_idea(idea: str) -> dict:
    """Check a new design idea against the GDD: lore conflicts (cited) plus a design review."""
    # TODO 1: blank idea -> fail("Describe the idea.")
    # TODO 2: r = run_check(idea, make_retriever(knowledge_base()), get_llm())  (same try/except)
    # TODO 3: r["error"] -> fail; else return r without its "error" key
    if not idea.strip():
        return fail("Describe the idea")
    try:
        r = run_check(idea, make_retriever(knowledge_base()), get_llm())
    except ValueError as exc:
        return fail(exc)
    if r["error"]:
        return fail(r["error"])
    return {k: v for k, v in r.items() if k != "error"}


@mcp.tool()
def list_versions(gdd: str) -> dict:
    """List the saved versions (v1 = original) of one GDD, oldest first."""
    return {"versions": versions.list_versions(gdd, VERSIONS_DIR)}
    


@mcp.tool()
def diff_versions(gdd: str, a: int, b: int) -> dict:
    """Show what changed between version a and version b of one GDD (unified diff)."""
    try:
        return {"diff": versions.diff_versions(gdd, int(a), int(b), VERSIONS_DIR)}
    except (ValueError, FileNotFoundError) as exc:
        return fail(exc)


def inbox():
    """The same suggestion inbox the app's Suggestions tab reads."""
    return SuggestionBox(SUGGESTIONS_DB, DOCS_DIR, VERSIONS_DIR)


@mcp.tool()
def submit_suggestion(fix: dict, author: str = "LoreKeeper agent") -> dict:
    """Send a fix (from suggest_fix) to the GDD owner's inbox. It is NOT applied until a person approves it."""
    try:
        sid = inbox().submit(fix, author)
    except ValueError as exc:
        return fail(exc)
    return {"suggestion_id": sid, "status": "pending_approval",
            "message": f"Suggestion #{sid} is waiting for the GDD owner in the Suggestions tab."}


@mcp.tool()
def list_suggestions() -> dict:
    """List suggestions still waiting for the owner, oldest first."""
    # TODO: return {"pending": [...]} with, for each s in inbox().pending(), only the keys
    #       id, author, file, before, after, reason
    keep = ("id", "author", "file", "before", "after", "reason")
    return {"pending": [{k: s[k] for k in keep} for s in inbox().pending()]}


if __name__ == "__main__":
    mcp.run()   # stdio transport
