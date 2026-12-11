"""Idea workshop: check a new design idea against the GDD."""

import json

VERDICTS = {"consistent", "conflicts", "unclear"}

CHECK_PROMPT = """You are a lore-consistency checker for a game design document (GDD).
Compare the designer's IDEA with the numbered GDD EXCERPTS.
Reply with JSON only, no other text, in exactly this shape:
{"verdict": "consistent" | "conflicts" | "unclear",
 "summary": "one or two sentences",
 "conflicts": [{"idea_says": "...", "gdd_says": "...", "excerpt": <excerpt number>}],
 "new_elements": ["things the idea adds that the GDD doesn't mention"]}
Only report a conflict if an excerpt clearly contradicts the idea, and cite its number.
If the excerpts don't cover the idea, use "unclear"."""


def parse_json(raw: str) -> dict:
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("No JSON found in model reply")
    return json.loads(raw[start:end + 1])   # include the closing }


def check_idea(idea, retriever, llm, k=8):
    # A: retrieve; stop early if nothing matches
    result = {"verdict": "unclear", "summary": "", "conflicts": [],
              "new_elements": [], "error": None}
    hits = retriever.search(idea, k)
    if not hits:
        result["summary"] = "Nothing in the GDD relates to this idea."
        return result

    # B: build the prompt
    excerpts = "\n\n".join(
        f"[{i}] Source: {chunk.citation}\n{chunk.text}"
        for i, (chunk, _score) in enumerate(hits, 1)
    )
    messages = [
        {"role": "system", "content": CHECK_PROMPT},
        {"role": "user", "content": f"IDEA:\n{idea}\n\nGDD EXCERPTS:\n{excerpts}"},
    ]

    # C: call the model safely
    try:
        data = parse_json(llm(messages))
    except Exception as exc:
        result["error"] = f"Couldn't check the idea: {exc}"
        return result

    # D: clean up the answer
    result["summary"] = data.get("summary", "")
    result["new_elements"] = data.get("new_elements", [])

    for c in data.get("conflicts", []):
        n = c.get("excerpt")
        if isinstance(n, int) and 1 <= n <= len(hits):
            c["source"] = hits[n - 1][0].citation
            result["conflicts"].append(c)

    verdict = data.get("verdict")
    if verdict not in VERDICTS:
        verdict = "unclear"
    if verdict == "conflicts" and not result["conflicts"]:
        verdict = "unclear"
    result["verdict"] = verdict
    return result