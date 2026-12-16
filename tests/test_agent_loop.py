"""
Tests for lorekeeper/agent_loop.py: an AI model (any model) drives LoreKeeper's MCP tools,
while the controller keeps the budget, the permissions and the evidence (Day 8 pattern).

The model is FakeModel (a script of replies) and the tools are FakeTools (canned results), so
these run instantly with no MCP server, no network and no API key.

API:
    ALLOWED_TOOLS             the only tool names the controller will run
    AGENT_PROMPT              the agent's system prompt (named constant, like SYSTEM_PROMPT)
    tools_for_model(mcp_tools) -> OpenAI tool-calling format; tools not in ALLOWED_TOOLS are left out
        mcp tool: {"name", "description", "inputSchema"}
        -> {"type": "function", "function": {"name", "description", "parameters"}}

    await run_agent(goal, llm_step, call_tool, tools, max_steps=8, max_suggestions=3) -> AgentRun
        llm_step(messages, tools) -> {"content": str, "tool_calls": [{"id", "name", "arguments": "<json>"}]}
        await call_tool(name, args) -> dict
        Each turn: ask the model; no tool calls -> status "success" (its text becomes the summary).
        Each tool call: bad JSON arguments, a tool not in ALLOWED_TOOLS, a repeated submit of the
        same fix, or a submit past max_suggestions -> NOT run, an error result goes back to the
        model, and the trace gets "bad_arguments" / "blocked_tool". The model sees every result as a
        {"role": "tool", "tool_call_id": <id>} message, after an assistant message listing its calls.
        Stops: "success", "budget_exhausted" (max_steps model turns), "llm_failure" (model raised),
        "tool_failure" (call_tool raised). Never raises.

    AgentRun.state = {"run_id", "goal", "steps", "max_steps", "suggestions" (ids), "max_suggestions",
                      "tools_used", "status", "termination_reason", "summary"}
    AgentRun.trace = [{"at", "event", ...}]  events include start, tool_called, blocked_tool, termination

    make_llm_step(client, model) -> llm_step using client.chat.completions.create(..., tools=...)
    save_run(run, folder) -> path of <run_id>.json; the trace goes to <run_id>.jsonl
"""
import asyncio
import json
from types import SimpleNamespace

from lorekeeper.agent_loop import (AGENT_PROMPT, ALLOWED_TOOLS, make_llm_step, run_agent, save_run,
                                   tools_for_model)

FIX = {"file": "lt.md", "before": "Teaches mirrors only.", "after": "Teaches mirrors, then prisms.", "reason": "gap"}
AUDIT = {"summary": "One gap.", "findings": [{"a_says": "prism", "b_says": "mirrors only", "severity": "high"}]}


def call(name, args=None, cid=None):
    """A tool call the fake model asks for."""
    return {"id": cid or f"call_{name}", "name": name, "arguments": json.dumps(args or {})}


def say(text="Done."):
    """A fake model turn with no tool calls (the agent is finished)."""
    return {"content": text, "tool_calls": []}


def turn(*calls):
    """A fake model turn that asks for tool calls."""
    return {"content": "", "tool_calls": list(calls)}


class FakeModel:
    """Returns the scripted turns in order and remembers the messages it saw."""

    def __init__(self, *turns, error=None):
        self.turns, self.error, self.seen = list(turns), error, []

    def __call__(self, messages, tools):
        self.seen.append([dict(m) for m in messages])
        if self.error:
            raise self.error
        return self.turns.pop(0) if self.turns else say()


class FakeTools:
    """Pretends to be the MCP server: canned results, remembers every call."""

    def __init__(self, error=None):
        self.calls, self.error, self.next_id = [], error, 1

    async def __call__(self, name, args):
        self.calls.append((name, args))
        if self.error:
            raise self.error
        if name == "audit_gdd":
            return AUDIT
        if name == "suggest_fix":
            return FIX
        if name == "submit_suggestion":
            self.next_id += 1
            return {"suggestion_id": self.next_id - 1, "status": "pending_approval"}
        return {"ok": True}


def go(model, tools=None, **kw):
    """Run the agent synchronously for a test."""
    tools = tools or FakeTools()
    return asyncio.run(run_agent("Audit lt.md", model, tools, [], **kw)), tools


# ---------- the tool list ----------

def test_tools_for_model_uses_openai_format():
    mcp = [{"name": "audit_gdd", "description": "Audit one GDD.",
            "inputSchema": {"type": "object", "properties": {"gdd": {"type": "string"}}}}]
    assert tools_for_model(mcp) == [{"type": "function", "function": {
        "name": "audit_gdd", "description": "Audit one GDD.",
        "parameters": {"type": "object", "properties": {"gdd": {"type": "string"}}}}}]


def test_tools_for_model_drops_tools_that_are_not_allowed():
    mcp = [{"name": "audit_gdd", "description": "x", "inputSchema": {}}, {"name": "apply_edit", "description": "y"}]
    assert [t["function"]["name"] for t in tools_for_model(mcp)] == ["audit_gdd"]


def test_no_write_tool_is_allowed_except_submitting_a_suggestion():
    for name in ALLOWED_TOOLS:
        assert not any(w in name for w in ("apply", "approve", "reject", "restore", "delete"))
    assert "submit_suggestion" in ALLOWED_TOOLS


def test_prompt_is_a_named_constant_that_keeps_humans_in_charge():
    assert "approve" in AGENT_PROMPT.lower() and "submit_suggestion" in AGENT_PROMPT


# ---------- the loop ----------

def test_full_run_audit_fix_submit_then_finish():
    model = FakeModel(turn(call("audit_gdd", {"gdd": "lt.md"})),
                      turn(call("suggest_fix", {"finding": AUDIT["findings"][0], "keep": "a"})),
                      turn(call("submit_suggestion", {"fix": FIX, "author": "agent"})),
                      say("Found 1 gap, submitted suggestion #1."))
    run, tools = go(model)
    assert run.state["status"] == "success"
    assert run.state["summary"] == "Found 1 gap, submitted suggestion #1."
    assert [c[0] for c in tools.calls] == ["audit_gdd", "suggest_fix", "submit_suggestion"]
    assert run.state["suggestions"] == [1] and run.state["steps"] == 4


def test_model_sees_its_calls_and_the_results():
    model = FakeModel(turn(call("audit_gdd", {"gdd": "lt.md"}, cid="c1")), say())
    go(model)
    second = model.seen[1]
    assert second[0]["role"] == "system" and second[1] == {"role": "user", "content": "Audit lt.md"}
    assert second[2]["role"] == "assistant" and second[2]["tool_calls"][0]["id"] == "c1"
    assert second[2]["tool_calls"][0]["function"]["name"] == "audit_gdd"
    assert second[3]["role"] == "tool" and second[3]["tool_call_id"] == "c1"
    assert json.loads(second[3]["content"]) == AUDIT


def test_several_calls_in_one_turn_all_run():
    model = FakeModel(turn(call("list_gdds", cid="a"), call("audit_gdd", {"gdd": "lt.md"}, cid="b")), say())
    run, tools = go(model)
    assert [c[0] for c in tools.calls] == ["list_gdds", "audit_gdd"]
    assert [m.get("tool_call_id") for m in model.seen[1] if m["role"] == "tool"] == ["a", "b"]


def test_unknown_tool_is_blocked_not_run():
    model = FakeModel(turn(call("apply_edit", {"file": "lt.md"})), say())
    run, tools = go(model)
    assert tools.calls == []
    assert any(e["event"] == "blocked_tool" for e in run.trace)
    assert json.loads(model.seen[1][-1]["content"])["error"] is True
    assert run.state["status"] == "success"


def test_bad_arguments_go_back_to_the_model():
    bad = {"id": "x", "name": "audit_gdd", "arguments": "{not json"}
    model = FakeModel(turn(bad), say())
    run, tools = go(model)
    assert tools.calls == [] and any(e["event"] == "bad_arguments" for e in run.trace)
    assert json.loads(model.seen[1][-1]["content"])["error"] is True


def test_same_fix_is_never_submitted_twice():
    model = FakeModel(turn(call("submit_suggestion", {"fix": FIX}, cid="1")),
                      turn(call("submit_suggestion", {"fix": FIX}, cid="2")), say())
    run, tools = go(model)
    assert [c[0] for c in tools.calls] == ["submit_suggestion"]
    assert run.state["suggestions"] == [1]
    assert "#1" in json.loads(model.seen[2][-1]["content"])["message"]


def test_suggestion_budget():
    fixes = [dict(FIX, after=f"version {i}") for i in range(3)]
    model = FakeModel(*[turn(call("submit_suggestion", {"fix": f}, cid=str(i))) for i, f in enumerate(fixes)], say())
    run, tools = go(model, max_suggestions=2)
    assert run.state["suggestions"] == [1, 2] and len(tools.calls) == 2
    assert any(e["event"] == "blocked_tool" for e in run.trace)


def test_step_budget_stops_a_model_that_never_finishes():
    model = FakeModel(*[turn(call("list_gdds", cid=str(i))) for i in range(10)])
    run, _ = go(model, max_steps=3)
    assert run.state["status"] == "budget_exhausted" and run.state["steps"] == 3
    assert "3" in run.state["termination_reason"]


def test_model_failure_is_a_status_not_a_crash():
    run, tools = go(FakeModel(error=RuntimeError("429 rate limit")))
    assert run.state["status"] == "llm_failure" and "429" in run.state["termination_reason"]
    assert tools.calls == []


def test_tool_failure_is_a_status_not_a_crash():
    run, _ = go(FakeModel(turn(call("list_gdds"))), FakeTools(error=OSError("server closed")))
    assert run.state["status"] == "tool_failure" and "server closed" in run.state["termination_reason"]


def test_tool_error_results_are_passed_on_and_the_run_continues():
    class ErrorTools(FakeTools):
        async def __call__(self, name, args):
            self.calls.append((name, args))
            return {"error": True, "message": "No GDD named 'x'."}
    model = FakeModel(turn(call("audit_gdd", {"gdd": "x"})), say("That GDD doesn't exist."))
    run, _ = go(model, ErrorTools())
    assert run.state["status"] == "success"
    assert "No GDD named" in model.seen[1][-1]["content"]


def test_trace_and_state_record_the_run():
    run, _ = go(FakeModel(turn(call("audit_gdd", {"gdd": "lt.md"})), say()))
    events = [e["event"] for e in run.trace]
    assert events[0] == "start" and "tool_called" in events and events[-1] == "termination"
    assert run.state["run_id"].startswith("RUN-") and run.state["tools_used"] == ["audit_gdd"]
    assert all("at" in e for e in run.trace)


# ---------- the real model wrapper and the saved report ----------

def test_make_llm_step_reads_tool_calls_from_the_client():
    sent = {}

    class Completions:
        def create(self, **kw):
            sent.update(kw)
            tc = SimpleNamespace(id="c9", function=SimpleNamespace(name="list_gdds", arguments="{}"))
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=None, tool_calls=[tc]))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
    step = make_llm_step(client, "some-model")
    out = step([{"role": "user", "content": "hi"}], [{"type": "function"}])
    assert out == {"content": "", "tool_calls": [{"id": "c9", "name": "list_gdds", "arguments": "{}"}]}
    assert sent["model"] == "some-model" and sent["tools"] == [{"type": "function"}]


def test_save_run_writes_report_and_trace(tmp_path):
    run, _ = go(FakeModel(turn(call("list_gdds")), say()))
    report = save_run(run, tmp_path)
    assert json.loads(report.read_text())["status"] == "success"
    lines = (tmp_path / f"{run.state['run_id']}.jsonl").read_text().splitlines()
    assert json.loads(lines[-1])["event"] == "termination"


# ---------- a model that invents a tool name (seen live on Groq) ----------

class InventsToolModel(FakeModel):
    """First call fails the way Groq does when the model calls a tool that doesn't exist."""

    def __call__(self, messages, tools):
        self.seen.append([dict(m) for m in messages])
        if len(self.seen) == 1:
            raise RuntimeError("Error code: 400 - {'error': {'message': \"tool call validation failed: attempted "
                               "to call tool 'check_implementation' which was not in request.tools\", "
                               "'code': 'tool_use_failed'}}")
        return say("Recovered.")


def test_invented_tool_name_is_corrected_not_fatal():
    model = InventsToolModel()
    tools = [{"type": "function", "function": {"name": "audit_gdd", "description": "", "parameters": {}}}]
    run = asyncio.run(run_agent("Audit lt.md", model, FakeTools(), tools))
    assert run.state["status"] == "success" and run.state["steps"] == 2
    assert any(e["event"] == "invalid_tool_call" for e in run.trace)
    correction = model.seen[1][-1]
    assert correction["role"] == "user" and "check_implementation" in correction["content"]
    assert "audit_gdd" in correction["content"]          # tells the model which tools exist
