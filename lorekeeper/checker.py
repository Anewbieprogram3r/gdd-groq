"""
Idea checker: does a proposed design idea contradict the GDD?

1. Retrieve the GDD sections most related to the idea.
2. Ask the LLM to compare the idea against them and reply in JSON.
3. Validate the JSON (citations must point to real excerpts) and render a report.

The LLM call is passed in as a function so the checker can be tested without an API key.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable

CHECK_PROMPT = """You are LoreKeeper, a meticulous game design reviewer.
A team member proposes a new design idea. Compare it ONLY against the numbered GDD excerpts.

Reply with a JSON object, no other text:
{
  "verdict": "consistent" | "conflicts" | "unclear",
  "summary": "one sentence",
  "conflicts": [
    {"idea_says": "...", "gdd_says": "...", "excerpt": <number>}
  ],
  "new_elements": ["things the idea introduces that the GDD never mentions"],
  "suggestion": "how to adjust the idea so it fits the GDD"
}

Rules:
- A conflict is a direct contradiction with something an excerpt states. Quote or closely
  paraphrase the excerpt in "gdd_says" and give its number.
- Something merely missing from the GDD is NOT a conflict: list it under "new_elements".
- If there are no conflicts, use "consistent" and an empty "conflicts" list.
- Use "unclear" only if the excerpts are not relevant enough to judge."""

VERDICT_LABEL = {
    "consistent": "✅ Consistent with the GDD",
    "conflicts": "❌ Conflicts with the GDD",
    "unclear": "❔ Not enough in the GDD to judge",
}


@dataclass
class CheckResult:
    verdict: str
    summary: str
    conflicts: list[dict] = field(default_factory=list)
    new_elements: list[str] = field(default_factory=list)
    suggestion: str = ""
    citations: list[str] = field(default_factory=list)  # excerpt number -> citation


def parse_result(raw: str, citations: list[str]) -> CheckResult:
    """Parse the model's JSON. Drop conflicts that cite excerpts that don't exist."""
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end < start:
        raise json.JSONDecodeError("no JSON object in reply", raw, 0)
    data = json.loads(raw[start:end + 1])
    conflicts = []
    for c in data.get("conflicts") or []:
        try:
            n = int(c.get("excerpt"))
        except (TypeError, ValueError):
            continue
        if 1 <= n <= len(citations):
            conflicts.append({"idea_says": str(c.get("idea_says", "")),
                              "gdd_says": str(c.get("gdd_says", "")), "excerpt": n})
    verdict = data.get("verdict", "unclear")
    if verdict not in VERDICT_LABEL:
        verdict = "unclear"
    if verdict == "conflicts" and not conflicts:   # claimed a conflict but couldn't cite it
        verdict = "unclear"
    if conflicts:
        verdict = "conflicts"
    return CheckResult(verdict, str(data.get("summary", "")), conflicts,
                       [str(x) for x in data.get("new_elements") or []],
                       str(data.get("suggestion", "")), citations)


def check_idea(idea: str, retriever, llm: Callable[[list[dict]], str], k: int = 8) -> CheckResult:
    hits = retriever.search(idea, k)
    if not hits:
        return CheckResult("unclear", "No part of the GDD relates to this idea.")
    citations = [chunk.citation for chunk, _ in hits]
    excerpts = "\n\n".join(f"[{i}] Source: {c.citation}\n{c.text}" for i, (c, _) in enumerate(hits, 1))
    messages = [
        {"role": "system", "content": CHECK_PROMPT},
        {"role": "user", "content": f"GDD excerpts:\n{excerpts}\n\nProposed idea:\n{idea}"},
    ]
    try:
        return parse_result(llm(messages), citations)
    except (json.JSONDecodeError, AttributeError):
        return CheckResult("unclear", "The model's reply could not be read. Try again.", citations=citations)


def to_markdown(r: CheckResult) -> str:
    out = [f"### {VERDICT_LABEL[r.verdict]}", r.summary]
    if r.conflicts:
        out.append("\n**Conflicts**")
        for c in r.conflicts:
            out.append(f"- **Idea:** {c['idea_says']}  \n  **GDD:** {c['gdd_says']}  \n"
                       f"  *Source: {r.citations[c['excerpt'] - 1]}*")
    if r.new_elements:
        out.append("\n**New to the GDD** (not conflicts, but the team should agree on them)")
        out += [f"- {e}" for e in r.new_elements]
    if r.suggestion:
        out.append(f"\n**Suggestion:** {r.suggestion}")
    return "\n".join(out)
