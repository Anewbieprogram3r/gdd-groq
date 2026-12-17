"""
LoreKeeper agent: let ANY model use LoreKeeper's tools through MCP, inside a bounded loop.

    MCP host/client (this file + a model of your choice)  ──MCP──►  mcp_server.py (LoreKeeper tools)

The model plans and calls tools (audit_gdd, suggest_fix, submit_suggestion, ...); the controller in
lorekeeper/agent_loop.py enforces the permitted tools, the step and suggestion budgets, and writes a
trace and report to agent_runs/. Fixes only ever land in the Suggestions inbox: a person approves.

Run:
    python agent.py --gdd Lantern_Tide_GDD.md                       (model from .env)
    python agent.py --gdd Lantern_Tide_GDD.md --provider groq
    python agent.py --gdd Lantern_Tide_GDD.md --provider ollama --model llama3.1:8b
The model must support tool calling (Groq Qwen/Llama, Ollama qwen2.5 / llama3.1, ...).
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from lorekeeper.agent_loop import make_llm_step, run_agent, save_run, tools_for_model
from lorekeeper.llm import make_client, settings_from_env

HERE = Path(__file__).resolve().parent
SERVER = HERE / "mcp_server.py"
RUNS_DIR = HERE / "agent_runs"   # git-ignored: one report + trace per run


def parse_args(argv=None):
    """Command-line options: which GDD, which model, and the budgets."""
    p = argparse.ArgumentParser(description="Let a model review a GDD with LoreKeeper's MCP tools.")
    p.add_argument("--gdd", required=True, help="GDD file name, e.g. Lantern_Tide_GDD.md")
    p.add_argument("--provider", help="ollama or groq (default: PROVIDER in .env)")
    p.add_argument("--model", help="model name (default: the provider's default)")
    p.add_argument("--max-steps", type=int, default=14)
    p.add_argument("--max-suggestions", type=int, default=3)
    return p.parse_args(argv)


async def main(args, llm_step=None):
    """Start the MCP server, connect, list its tools, run the agent loop and save the report."""
    load_dotenv(HERE / ".env")
    settings = settings_from_env(["--provider", args.provider] if args.provider else [])
    if llm_step is None:
        client, model = make_client(settings["provider"], settings["api_key"], args.model or settings["model"])
        llm_step = make_llm_step(client, model, settings["max_tokens"])
        print(f"Agent model: {settings['provider']} / {model}")
    server = StdioServerParameters(command=sys.executable, args=[str(SERVER), "--provider", settings["provider"]])
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            tools = tools_for_model([t.model_dump() for t in listed.tools])

            async def call_tool(name, tool_args):
                """Call one MCP tool and return its JSON result as a dict."""
                print(f"  -> {name}({json.dumps(tool_args)[:80]})")
                result = await session.call_tool(name, tool_args)
                text = result.content[0].text if result.content else "{}"
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    return {"error": True, "message": text[:500]}

            goal = (f"Review the GDD '{args.gdd}'. Audit it, write fixes for its findings (high severity first), "
                    f"and submit the good ones as suggestions for the owner.")
            run = await run_agent(goal, llm_step, call_tool, tools, args.max_steps, args.max_suggestions)
    report = save_run(run, RUNS_DIR)
    s = run.state
    print(f"\n{s['status']}: {s['termination_reason']}")
    print(f"Steps {s['steps']}/{s['max_steps']}, suggestions {s['suggestions']}, tools used {s['tools_used']}")
    if s["summary"]:
        print(f"\n{s['summary']}")
    print(f"\nReport: {report}")
    return run


if __name__ == "__main__":
    try:
        asyncio.run(main(parse_args()))
    except ValueError as exc:          # bad PROVIDER or missing key
        raise SystemExit(str(exc))
