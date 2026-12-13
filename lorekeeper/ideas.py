"""
Check a new idea (Review tab): review it against the GDD, and suggest GDD fixes.
propose_fix is also used by audit.fix_for_finding.

check_idea  -> two verdicts in one model call:
               lore:   consistent / conflicts / unclear (does it contradict a stated fact?)
               design: accept / revise / reject (does it fit the pillars, scope and tone?)
propose_fix -> for one conflict, the model suggests a {before, after} edit to the GDD,
               which edits.apply_edit can then apply safely.

The model is passed in as `llm(messages) -> str`, so tests use a fake model and the
app uses the real one (Ollama or Groq). Nothing the model says is trusted blindly:
every conflict or reason must point at a real retrieved excerpt, or it is dropped.
"""

import json
import re

VERDICTS = {"consistent", "conflicts", "unclear"}   # lore verdicts
DECISIONS = {"accept", "revise", "reject"}          # design decisions ("unclear" if none)

# System prompt for check_idea. The few-shot examples at the end keep the design
# review from rejecting simple balance or lore tweaks.

CHECK_PROMPT = """You are a supportive lead designer reviewing a new idea for a game design document (GDD).
Compare the designer's IDEA with the numbered GDD EXCERPTS.
Reply with JSON only, no other text, in exactly this shape:
{"verdict": "consistent" | "conflicts" | "unclear",
 "summary": "one or two sentences",
 "conflicts": [{"idea_says": "...", "gdd_says": "...", "excerpt": <excerpt number>}],
 "new_elements": ["things the idea adds that the GDD doesn't mention"],
 "design": {"decision": "accept" | "revise" | "reject",
            "reasons": [{"reason": "...", "excerpt": <excerpt number>}],
            "revised_idea": "only for revise: the idea rewritten so it fits"}}
A conflict means the idea changes or contradicts a fact the excerpts state
(e.g. a number, who drops what, which attack works). Cite its excerpt number.
Adding something new the GDD doesn't mention is NOT a conflict: list it in
new_elements and use "consistent".
Use "unclear" only if the excerpts are unrelated to the idea.
Then review the idea as a supportive lead designer. Judge it against the game's
pillars, scope (team size, play length) and tone in the excerpts:
- accept: fits the pillars and scope as written.
- revise: the DEFAULT for most ideas. Use it for tweaks to existing rules or numbers,
  balance changes, lore clashes, or ideas that need trimming. Put a version that
  would fit in revised_idea.
- reject: ONLY if the idea would break a core pillar or blow the scope
  (e.g. multiplayer, open world, a different genre). Changing a rule is NOT a reason to reject.
Examples:
- "Type A ghosts should be weak to ranged" -> revise (a balance tweak)
- "Nancie drops Key #1 instead of Key #2" -> revise (a lore change; the GDD can be updated)
- "Add online 4-player co-op" -> reject (blows scope: single-player, 10-15 min game)
- "Add an open-world city to drive around" -> reject (different genre)
Back every reason with an excerpt number."""


def parse_json(raw: str) -> dict:
    """Pull the JSON object out of a model reply, even inside ```code fences``` or chatter.

    Raises ValueError if there is no JSON object.
    """
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("No JSON found in model reply")
    return json.loads(raw[start:end + 1])   # include the closing }


def cite(items, hits):
    """Keep only items whose "excerpt" points at a real hit, adding its "source"."""
    kept = []
    for item in items:
        try:
            n = int(str(item.get("excerpt")).strip("[] "))
        except ValueError:
            continue
        if 1 <= n <= len(hits):
            item["source"] = hits[n - 1][0].citation
            kept.append(item)
    return kept


def check_idea(idea, retriever, llm, k=8):
    """Review `idea` against the GDD. Returns a dict:

    {"verdict": "consistent" | "conflicts" | "unclear",
     "summary": str,
     "conflicts": [{"idea_says", "gdd_says", "excerpt", "source"}],
     "new_elements": [str],
     "design": {"decision": "accept" | "revise" | "reject" | "unclear",
                "reasons": [{"reason", "source"}],
                "revised_idea": str},      # only filled for "revise"
     "error": str | None}                  # set if the model failed; never raises

    Safety rules applied to the model's answer:
    - conflicts/reasons citing a made-up excerpt number are dropped
    - "conflicts" with no valid conflict left becomes "unclear"
    - "reject" with no valid reason becomes "revise" (rejecting needs evidence)
    - an idea with lore conflicts can't be "accept"ed
    - if nothing in the GDD matches the idea, the model isn't called at all
    """
    # A: retrieve; stop early if nothing matches
    result = {"verdict": "unclear", "summary": "", "conflicts": [],
              "new_elements": [], "error": None,
              "design": {"decision": "unclear", "reasons": [], "revised_idea": ""}}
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

    result["conflicts"] = cite(data.get("conflicts", []), hits)

    design = data.get("design") or {}
    reasons = [{"reason": r.get("reason", ""), "source": r["source"]}
               for r in cite(design.get("reasons", []), hits)]
    decision = design.get("decision")
    if decision not in DECISIONS:
        decision = "unclear"
    if decision == "reject" and not reasons:      # rejecting needs evidence
        decision = "revise"
    if decision == "accept" and result["conflicts"]:  # can't accept a lore clash
        decision = "revise"
    result["design"] = {"decision": decision, "reasons": reasons,
                        "revised_idea": design.get("revised_idea", "") if decision == "revise" else ""}

    verdict = data.get("verdict")
    if verdict not in VERDICTS:
        verdict = "unclear"
    if verdict == "conflicts" and not result["conflicts"]:
        verdict = "unclear"
    result["verdict"] = verdict
    return result


# System prompt for propose_fix. Small models tend to join lines or paraphrase,
# so it asks for ONE line copied exactly (find_quote also tolerates small differences).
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
    """Ask the model how to change the GDD so it agrees with `idea`.

    conflict: one item from check_idea(...)["conflicts"] (uses its "source" citation).
    chunks:   the knowledge base, used to find the cited section's text.
    Returns {"file", "before", "after", "reason", "error"}. On success `before` is the
    real text from the GDD, ready for edits.apply_edit. Never raises.
    """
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