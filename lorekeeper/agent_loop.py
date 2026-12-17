"""
The LoreKeeper agent loop (Day 8 pattern): a model, ANY model, drives LoreKeeper's MCP tools,
while this controller keeps the budget, the permissions and the evidence.

The model only PROPOSES tool calls. The controller decides whether each one may run:
- only tools in ALLOWED_TOOLS run (there is no apply/approve tool on the server anyway);
- at most `max_steps` model turns and `max_suggestions` suggestions per run;
- the same fix is never submitted twice in one run (idempotent, like the lab's request key);
- every step is written to a trace, and the run ends with a report and an exact status:
  success, budget_exhausted, llm_failure or tool_failure.

The model and the tools are passed in (llm_step, call_tool), so tests use fakes and need no
network, no MCP server and no API key. agent.py wires in the real MCP session and model.
"""
import json
import uuid
from pathlib import Path
from datetime import datetime, timezone

# Only what the review job needs: fewer tools keep the model on task (with versions and the inbox
# listed, it wandered between them instead of fixing). The MCP server still offers all tools to other hosts.
ALLOWED_TOOLS = {"list_gdds", "search_gdd", "audit_gdd", "suggest_fix", "submit_suggestion"}

AGENT_PROMPT = """You are LoreKeeper's review agent for a game design document (GDD).
Use the tools to: audit the GDD, write a fix for each finding with suggest_fix (high severity first;
the audit's high/low rating varies between runs, so low findings count too),
and send each good fix with submit_suggestion so the GDD owner can approve or reject it.
You can never change the GDD yourself; a person approves every change.
Check a fix before you submit it: it must not drop information the GDD needs.
suggest_fix needs BOTH arguments: finding = one finding object copied exactly from the
"findings" list that audit_gdd returned (a JSON object, not a string), and keep = "a" or "b"
(the side that is right). submit_suggestion needs the fix object that suggest_fix returned.
Only call tools from the tool list, spelled exactly as listed. Never repeat a call you already made.
If the audit finds no findings at all, say so and stop.
When you are done, reply with a short summary of what you found and submitted, and call no tools."""


def tools_for_model(mcp_tools):
    """Turn MCP tools ({name, description, inputSchema}) into the OpenAI tool-calling format."""
    return [{"type": "function",
             "function": {"name": t["name"], "description": t.get("description") or "",
                          "parameters": t.get("inputSchema") or {"type": "object", "properties": {}}}}
            for t in mcp_tools if t["name"] in ALLOWED_TOOLS]


class AgentRun:
    """One bounded run: the state, trace and report of the agent loop."""

    def __init__(self, goal, max_steps=8, max_suggestions=3):
        """Start a run with a goal and its budgets."""
        self.state = {"run_id": f"RUN-{uuid.uuid4().hex[:8].upper()}", "goal": goal,
                      "steps": 0, "max_steps": max_steps,
                      "suggestions": [], "max_suggestions": max_suggestions,
                      "tools_used": [], "status": "running", "termination_reason": "", "summary": ""}
        self.trace = []
        self._submitted = {}   # (file, before, after) -> suggestion id

    def log(self, event, **data):
        """Add one timestamped event to the trace."""
        self.trace.append({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, **data})

    def finish(self, status, reason):
        """Stop the run with an exact status and reason."""
        self.state["status"], self.state["termination_reason"] = status, reason
        self.log("termination", status=status, reason=reason)
        return self.state

    def check_call(self, name, args):
        """None if the call may run, otherwise the reason it is refused."""
        if name not in ALLOWED_TOOLS:
            return f"Tool '{name}' is not permitted."
        if name == "submit_suggestion":
            fix = args.get("fix") or {}
            key = (fix.get("file"), fix.get("before"), fix.get("after"))
            if key in self._submitted:
                return f"Already submitted as suggestion #{self._submitted[key]}."
            if len(self.state["suggestions"]) >= self.state["max_suggestions"]:
                return "Suggestion budget used up for this run."
        return None

    def record(self, name, args, result):
        """Remember a successful submit so the same fix is never sent twice."""
        if name == "submit_suggestion" and isinstance(result, dict) and "suggestion_id" in result:
            fix = args.get("fix") or {}
            self._submitted[(fix.get("file"), fix.get("before"), fix.get("after"))] = result["suggestion_id"]
            self.state["suggestions"].append(result["suggestion_id"])


async def run_agent(goal, llm_step, call_tool, tools, max_steps=8, max_suggestions=3):
    """Let the model work towards `goal` with the tools, inside the budgets. Returns the AgentRun.

    llm_step(messages, tools) -> {"content": str, "tool_calls": [{"id", "name", "arguments": json str}]}
    call_tool(name, args) -> awaitable dict (the MCP tool's result; errors come back as {"error": True, ...})
    """
    run = AgentRun(goal, max_steps, max_suggestions)
    messages = [{"role": "system", "content": AGENT_PROMPT}, {"role": "user", "content": goal}]
    run.log("start", goal=goal)
    while run.state["steps"] < max_steps:
        run.state["steps"] += 1
        try:
            reply = llm_step(messages, tools)
        except Exception as exc:
            if "tool_use_failed" in str(exc):          # bad tool name or arguments: tell the model why
                names = ", ".join(t["function"]["name"] for t in tools)
                run.log("invalid_tool_call", error=str(exc)[:300])
                messages.append({"role": "user", "content": f"That tool call was rejected: {str(exc)[:500]}. "
                                                            f"Fix it and try again. Use only these tools: {names}."})
                continue
            run.finish("llm_failure", f"Model call failed: {exc}")
            return run
        calls = reply.get("tool_calls") or []
        if not calls:
            run.state["summary"] = reply.get("content") or ""
            run.finish("success", "the model finished and called no more tools")
            return run
        messages.append({"role": "assistant", "content": reply.get("content") or "",
                         "tool_calls": [{"id": c["id"], "type": "function",
                                         "function": {"name": c["name"], "arguments": c.get("arguments") or "{}"}}
                                        for c in calls]})
        for c in calls:
            try:
                args = json.loads(c.get("arguments") or "{}")
                if not isinstance(args, dict):
                    raise ValueError("arguments must be a JSON object")
            except ValueError as exc:
                result = {"error": True, "message": f"Bad arguments: {exc}"}
                run.log("bad_arguments", tool=c["name"])
            else:
                refusal = run.check_call(c["name"], args)
                if refusal:
                    result = {"error": True, "message": refusal}
                    run.log("blocked_tool", tool=c["name"], reason=refusal)
                else:
                    try:
                        result = await call_tool(c["name"], args)
                    except Exception as exc:
                        run.finish("tool_failure", f"{c['name']} failed: {exc}")
                        return run
                    run.state["tools_used"].append(c["name"])
                    run.record(c["name"], args, result)
                    run.log("tool_called", tool=c["name"], error=bool(isinstance(result, dict) and result.get("error")))
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(result)})
    run.finish("budget_exhausted", f"step budget of {max_steps} reached")
    return run


def make_llm_step(client, model, max_tokens=900):
    """Wrap an OpenAI-compatible client (Groq, Ollama, ...) as llm_step(messages, tools)."""
    def llm_step(messages, tools):
        """One model turn: its text and the tool calls it wants."""
        response = client.chat.completions.create(model=model, messages=messages, tools=tools,
                                                  tool_choice="auto", temperature=0.2, max_tokens=max_tokens)
        msg = response.choices[0].message
        calls = [{"id": c.id, "name": c.function.name, "arguments": c.function.arguments or "{}"}
                 for c in (msg.tool_calls or [])]
        return {"content": msg.content or "", "tool_calls": calls}
    return llm_step


def save_run(run, folder="agent_runs"):
    """Write the report (<run_id>.json) and the trace (<run_id>.jsonl); return the report path."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    report = folder / f"{run.state['run_id']}.json"
    report.write_text(json.dumps(run.state, indent=2), encoding="utf-8")
    with (folder / f"{run.state['run_id']}.jsonl").open("w", encoding="utf-8") as f:
        for event in run.trace:
            f.write(json.dumps(event) + "\n")
    return report
