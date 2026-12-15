"""
Tests for mcp_server.py: LoreKeeper's tools for an AI agent, over MCP (Day 7 pattern).

The server lets an agent (Claude Desktop, MCP Inspector, or our own controller) LOOK at a GDD
and SUGGEST fixes, but never change it: the only write tool is submit_suggestion, which puts a
fix in the owner's inbox. Approving stays a human click in the app (least privilege).

The tools are plain functions (FastMCP's @mcp.tool() returns the function unchanged), so the
tests call them directly. Each test points the server at a temporary docs/ folder, version
store and inbox, and replaces the model with FakeLLM, so no Ollama, Groq or network is needed.

API (every tool returns a dict; on a problem it returns {"error": True, "message": "..."}
and never raises, so the agent gets a readable reason instead of a crash):

    list_gdds()                     -> {"gdds": ["Lantern_Tide_GDD.md", ...]}   sorted, no duplicates
    search_gdd(query, k=5)          -> {"results": [{"citation", "text"}]}      k is kept within 1..10
    audit_gdd(gdd)                  -> {"summary", "findings": [...]}           findings as in audit.py
    suggest_fix(finding, keep)      -> {"file", "before", "after", "reason"}    keep is "a" or "b"
    check_idea(idea)                -> {"verdict", "summary", "conflicts", "design", ...}
    list_versions(gdd)              -> {"versions": [{"n", "time", "note"}]}
    diff_versions(gdd, a, b)        -> {"diff": "..."}
    submit_suggestion(fix, author)  -> {"suggestion_id": n, "status": "pending_approval", "message"}
    list_suggestions()              -> {"pending": [{"id", "author", "file", "before", "after", "reason"}]}

    read_gdd(name)  (MCP resource gdd://{name}) -> the GDD's text, or a "not found" message.

Module settings the tests replace: DOCS_DIR, VERSIONS_DIR, SUGGESTIONS_DB, and get_llm().
"""
import asyncio
import json

import pytest

import mcp_server
from lorekeeper.suggestions import SuggestionBox
from lorekeeper.versions import save_version

GDD_TEXT = """# Lantern Tide

## Mechanics

### The Lamp Room
The Lamp Room at the top of the lighthouse requires 3 keys: one from each keeper's trial.

## Levels

### Level 06 Storm Warden
The final boss gives the second key to the Lamp Room when defeated by the player.
"""


class FakeLLM:
    """Pretends to be the model: returns a canned reply and counts calls."""

    def __init__(self, reply="{}"):
        self.reply = reply if isinstance(reply, str) else json.dumps(reply)
        self.calls = 0

    def __call__(self, messages):
        self.calls += 1
        return self.reply


@pytest.fixture
def server(tmp_path, monkeypatch):
    """Point the server at a temp docs/ (one GDD), version store and inbox; fake model."""
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "Lantern_Tide_GDD.md").write_text(GDD_TEXT, encoding="utf-8")
    monkeypatch.setattr(mcp_server, "DOCS_DIR", str(docs))
    monkeypatch.setattr(mcp_server, "VERSIONS_DIR", str(tmp_path / "versions"))
    monkeypatch.setattr(mcp_server, "SUGGESTIONS_DB", str(tmp_path / "suggestions.db"))
    llm = FakeLLM()
    monkeypatch.setattr(mcp_server, "get_llm", lambda: llm)
    return {"docs": docs, "llm": llm, "tmp": tmp_path}


def is_error(result):
    """True if a tool returned the error shape."""
    return isinstance(result, dict) and result.get("error") is True and result.get("message")


FINDING = {"a_says": "requires 3 keys", "a_source": "Lantern_Tide_GDD.md (Mechanics > The Lamp Room)",
           "b_says": "gives the second key", "b_source": "Lantern_Tide_GDD.md (Levels > Level 06 Storm Warden)",
           "explanation": "test", "severity": "low"}
FIX = {"file": "Lantern_Tide_GDD.md", "before": "requires 3 keys", "after": "requires 2 keys", "reason": "Shorter late game"}


# ---------- the tool list itself (least privilege) ----------

def tool_names():
    """Names of the tools the server really exposes over MCP."""
    return {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}


def test_server_exposes_exactly_the_planned_tools():
    assert tool_names() == {"list_gdds", "search_gdd", "audit_gdd", "suggest_fix", "check_idea",
                            "list_versions", "diff_versions", "submit_suggestion", "list_suggestions"}


def test_no_tool_can_change_the_gdd_directly():
    for name in tool_names():
        assert not any(word in name for word in ("apply", "approve", "reject", "restore", "delete", "write"))


def test_every_tool_has_a_description():
    for tool in asyncio.run(mcp_server.mcp.list_tools()):
        assert tool.description and len(tool.description) > 15, tool.name


# ---------- looking things up ----------

def test_list_gdds(server):
    (server["docs"] / "Neon_GDD.md").write_text("# Neon\nA racing game about noodles and neon streets.", encoding="utf-8")
    assert mcp_server.list_gdds() == {"gdds": ["Lantern_Tide_GDD.md", "Neon_GDD.md"]}


def test_search_finds_the_section_with_a_citation(server):
    r = mcp_server.search_gdd("How many keys does the Lamp Room need?")
    assert "Lamp Room" in r["results"][0]["citation"]
    assert "3 keys" in r["results"][0]["text"]


def test_search_keeps_k_in_range(server):
    assert len(mcp_server.search_gdd("keys", k=500)["results"]) <= 10
    assert len(mcp_server.search_gdd("keys", k=0)["results"]) >= 1


def test_search_blank_query_is_an_error(server):
    assert is_error(mcp_server.search_gdd("   "))


def test_read_gdd_resource_returns_the_text(server):
    assert "requires 3 keys" in mcp_server.read_gdd("Lantern_Tide_GDD.md")


def test_read_gdd_refuses_paths_outside_docs(server):
    (server["tmp"] / "secret.md").write_text("API key here", encoding="utf-8")
    for name in ("../secret.md", "missing.md"):
        assert "API key" not in mcp_server.read_gdd(name)
        assert "not found" in mcp_server.read_gdd(name).lower()


# ---------- audit, fix, idea (the model is called) ----------

def test_audit_returns_cited_findings(server):
    server["llm"].reply = json.dumps({"summary": "One problem.", "findings": [
        {"a": 1, "b": 2, "a_says": "3 keys", "b_says": "second key", "explanation": "x", "severity": "high"}]})
    r = mcp_server.audit_gdd("Lantern_Tide_GDD.md")
    assert r["summary"] == "One problem."
    assert "Lamp Room" in r["findings"][0]["a_source"] and "Storm Warden" in r["findings"][0]["b_source"]


def test_audit_unknown_gdd_is_an_error_without_calling_the_model(server):
    assert is_error(mcp_server.audit_gdd("Nope.md"))
    assert server["llm"].calls == 0


def test_audit_model_failure_is_an_error(server):
    server["llm"].reply = "sorry, no JSON today"
    assert is_error(mcp_server.audit_gdd("Lantern_Tide_GDD.md"))


def test_suggest_fix_previews_but_does_not_edit(server):
    server["llm"].reply = json.dumps({"before": "gives the second key to the Lamp Room",
                                      "after": "gives the third key to the Lamp Room", "reason": "Match 3 keys"})
    r = mcp_server.suggest_fix(FINDING, "a")
    assert r["file"] == "Lantern_Tide_GDD.md" and r["after"] == "gives the third key to the Lamp Room"
    assert (server["docs"] / "Lantern_Tide_GDD.md").read_text(encoding="utf-8") == GDD_TEXT


def test_suggest_fix_bad_keep_or_finding_is_an_error(server):
    assert is_error(mcp_server.suggest_fix(FINDING, "both"))
    assert is_error(mcp_server.suggest_fix({"a_says": "x"}, "a"))   # missing fields, no crash


def test_check_idea_returns_the_review(server):
    server["llm"].reply = json.dumps({"verdict": "consistent", "summary": "Fits.", "conflicts": [],
                                      "new_elements": [], "design": {"decision": "accept", "reasons": []}})
    r = mcp_server.check_idea("Add a fishing minigame at the Lamp Room")
    assert r["verdict"] == "consistent" and r["design"]["decision"] == "accept"


def test_check_idea_blank_is_an_error(server):
    assert is_error(mcp_server.check_idea(""))


# ---------- versions (read-only) ----------

def test_list_and_diff_versions(server):
    path = server["docs"] / "Lantern_Tide_GDD.md"
    save_version(path, "Original", mcp_server.VERSIONS_DIR)
    path.write_text(GDD_TEXT.replace("3 keys", "2 keys"), encoding="utf-8")
    save_version(path, "Fix", mcp_server.VERSIONS_DIR)
    assert [v["n"] for v in mcp_server.list_versions("Lantern_Tide_GDD.md")["versions"]] == [1, 2]
    diff = mcp_server.diff_versions("Lantern_Tide_GDD.md", 1, 2)["diff"]
    assert "-The Lamp Room at the top of the lighthouse requires 3 keys" in diff
    assert "+The Lamp Room at the top of the lighthouse requires 2 keys" in diff


def test_versions_of_unknown_gdd_or_bad_numbers(server):
    assert mcp_server.list_versions("Nope.md") == {"versions": []}
    assert is_error(mcp_server.diff_versions("Lantern_Tide_GDD.md", 1, 9))


# ---------- the inbox: the agent's only way to propose a change ----------

def test_submit_suggestion_waits_for_the_owner(server):
    r = mcp_server.submit_suggestion(FIX, "Audit agent")
    assert r["suggestion_id"] == 1 and r["status"] == "pending_approval"
    assert (server["docs"] / "Lantern_Tide_GDD.md").read_text(encoding="utf-8") == GDD_TEXT   # untouched
    box = SuggestionBox(mcp_server.SUGGESTIONS_DB, mcp_server.DOCS_DIR, mcp_server.VERSIONS_DIR)
    assert box.get(1)["author"] == "Audit agent" and box.get(1)["status"] == "pending"


def test_submit_suggestion_default_author_and_bad_fix(server):
    assert mcp_server.submit_suggestion(FIX)["suggestion_id"] == 1
    assert "agent" in mcp_server.list_suggestions()["pending"][0]["author"].lower()
    assert is_error(mcp_server.submit_suggestion({"file": "Lantern_Tide_GDD.md", "before": "", "after": "x"}))


def test_list_suggestions_shows_pending_only(server):
    mcp_server.submit_suggestion(FIX, "A")
    mcp_server.submit_suggestion(FIX, "B")
    SuggestionBox(mcp_server.SUGGESTIONS_DB, mcp_server.DOCS_DIR, mcp_server.VERSIONS_DIR).reject(1, "no")
    pending = mcp_server.list_suggestions()["pending"]
    assert [p["id"] for p in pending] == [2]
    assert set(pending[0]) >= {"id", "author", "file", "before", "after", "reason"}


def test_missing_model_settings_become_an_error(server, monkeypatch):
    def broken():
        raise ValueError("GROQ_API_KEY not found.")
    monkeypatch.setattr(mcp_server, "get_llm", broken)
    r = mcp_server.audit_gdd("Lantern_Tide_GDD.md")
    assert is_error(r) and "GROQ_API_KEY" in r["message"]
