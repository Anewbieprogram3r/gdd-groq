# LoreKeeper Agent Contract

The contract for `agent.py` (controller: `lorekeeper/agent_loop.py`), in the same shape as the
Day 8 lab contracts. Any model with tool calling can play the agent; this contract stays the same.

## Goal

Review one named GDD: audit it, write a fix for each finding (high severity first, at most 3), and send good fixes to
the GDD owner's Suggestions inbox. End with a short summary of what was found and submitted.

## State

- The goal and the GDD name
- Steps used / `max_steps` (default 14 model turns in agent.py; a bad tool call costs a turn)
- Suggestions submitted / `max_suggestions` (default 3), and which fixes were already sent
- Tools used, the trace (`agent_runs/<run_id>.jsonl`) and the report (`agent_runs/<run_id>.json`)

## Permitted tools

`list_gdds`, `search_gdd`, `audit_gdd`, `suggest_fix` (read or preview only) and
`submit_suggestion` (writes only to the inbox). Any other tool name is refused by the controller and
never reaches the server. The other MCP tools (versions, inbox list, idea check) are left out on
purpose: with them listed, a test run wandered between them until the step budget ran out.

## Authority

The agent may read every GDD, preview fixes and **propose** them. It may not apply, approve,
reject or restore anything: those tools do not exist on the server, and the controller refuses
unknown tools. The same fix is never submitted twice in one run. A person approves every change
in the app's Suggestions tab, where a stale fix fails safely instead of overwriting newer text.

## Evidence and exit

Every run writes a trace of each step (tool called, blocked, bad arguments, invalid tool call sent
back to the model) and a final report.
It stops with exactly one status: `success` (the model finished), `budget_exhausted` (step limit),
`llm_failure` (the model call failed) or `tool_failure` (the MCP server failed). The submitted
suggestions are the evidence the owner reviews; nothing in the GDD changes until they approve.
