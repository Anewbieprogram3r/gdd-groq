"""Idea workshop: check a new design idea against the GDD."""

import json
import re

VERDICTS = {"consistent", "conflicts", "unclear"}

CHECK_PROMPT = """You are a lore-consistency checker for a game design document (GDD).
Compare the designer's IDEA with the numbered GDD EXCERPTS.
Reply with JSON only, no other text, in exactly this shape:
{"verdict": "consistent" | "conflicts" | "unclear",
 "summary": "one or two sentences",
 "conflicts": [{"idea_says": "...", "gdd_says": "...", "excerpt": <excerpt number>}],
 "new_elements": ["things the idea adds that the GDD doesn't mention"]}
A conflict means the idea changes or contradicts a fact the excerpts state
(e.g. a number, who drops what, which attack works). Cite its excerpt number.
Adding something new the GDD doesn't mention is NOT a conflict: list it in
new_elements and use "consistent".
Use "unclear" only if the excerpts are unrelated to the idea."""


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
        try:
            n = int(str(c.get("excerpt")).strip("[] "))
        except ValueError:
            continue
        if 1 <= n <= len(hits):
            c["source"] = hits[n - 1][0].citation
            result["conflicts"].append(c)

    verdict = data.get("verdict")
    if verdict not in VERDICTS:
        verdict = "unclear"
    if verdict == "conflicts" and not result["conflicts"]:
        verdict = "unclear"
    result["verdict"] = verdict
    return result

FIX_PROMPT = """Rewrite part of a GDD section so it agrees with the designer's new idea.
Reply with JSON only: {"before": "...", "after": "...", "reason": "one sentence"}
Rules for "before":
- copy ONE short line from the SECTION, exactly as written (same punctuation and symbols)
- do not join lines, paraphrase, or add list dashes
"after" is that same line rewritten."""


def find_quote(text, quote):
    """Find `quote` in `text`, ignoring spacing/line-break differences and ' vs ’.
    Returns the REAL text from `text` (so apply_edit can find it), or None."""
    words = quote.split()
    if not words:
        return None
    pattern = r"\s+".join(re.escape(w) for w in words)
    pattern = pattern.replace("'", "['\u2019]")
    match = re.search(pattern, text)
    return match.group(0) if match else None


def propose_fix(idea, conflict, chunks, llm):
    result = {"file": "", "before": "", "after": "", "reason": "", "error": None}

    # A: find the cited section; stop if it's not there
    chunk = next((c for c in chunks if c.citation == conflict.get("source")), None)
    if chunk is None:
        result["error"] = "Couldn't find the cited GDD section."
        return result
    result["file"] = chunk.source

    # B: build the prompt
    messages = [
        {"role": "system", "content": FIX_PROMPT},
        {"role": "user", "content":
            f"IDEA:\n{idea}\n\n"
            f"CONFLICT: the idea says {conflict.get('idea_says')}, "
            f"the GDD says {conflict.get('gdd_says')}\n\n"
            f"SECTION ({chunk.citation}):\n{chunk.text}"},
    ]

    # C: call the model safely
    try:
        data = parse_json(llm(messages))
    except Exception as exc:
        result["error"] = f"Couldn't suggest a fix: {exc}"
        return result

    # D: safety checks
    data = {str(k).strip(): v for k, v in data.items()}   # "\nafter" -> "after"
    after = str(data.get("after", ""))
    before = find_quote(chunk.text, str(data.get("before", "")))
    if before is None:
        result["error"] = "The model didn't quote the GDD exactly, so the fix can't be applied safely."
        return result
    if not after.strip() or after.split() == before.split():
        result["error"] = "The model didn't suggest an actual change."
        return result

    result["before"] = before
    result["after"] = after
    result["reason"] = str(data.get("reason", ""))
    return result