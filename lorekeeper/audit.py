"""
GDD audit (Review tab): find places where one GDD contradicts itself or leaves a gap,
then turn one finding into a safe fix.

Three steps, each its own function or module:
- audit_gdd        diagnose: one model call over the whole file, returns cited findings. Read-only.
- fix_for_finding  prescribe: for ONE finding and the side the user says is right, ask the model
                   for an exact before -> after rewrite of the other side (preview only).
- edits.apply_edit apply: plain code, no AI, writes the change after safety checks.
"""
from lorekeeper.ideas import parse_json, propose_fix

AUDIT_PROMPT = """You are a lead designer auditing a game design document (GDD) for problems.
You get numbered excerpts from ONE GDD. Report two kinds of problems:
1. CONTRADICTION: two excerpts disagree about the same thing. Pay special attention to NAMES:
   the same enemy, item, character or attack called different names in different sections
   (including asset and audio lists, e.g. file names) is a contradiction.
2. GAP: a mechanic is defined in one excerpt, but another excerpt that should cover it
   (e.g. a tutorial that teaches the attacks) leaves it out.
Do NOT report vague wording, style, or one section simply adding new detail.
Reply with JSON only:
{"summary": "one sentence",
 "findings": [{"a": 1, "b": 3, "a_says": "short quote", "b_says": "short quote",
               "explanation": "why this is a problem", "severity": "high or low"}]}
Use "high" if it would confuse the team or players. Most serious first. If there are none, return an empty list."""


def audit_gdd(chunks, llm, source) -> dict:
    """Audit one GDD file (source) for contradictions and gaps between its sections.

    The GDD is small (a few thousand tokens), so every section goes into ONE model call.
    The model's findings are checked in code: section numbers must be ints in range and
    different, duplicate pairs are dropped, severity becomes "high" or "low", and the
    citations are filled from our own chunks (never trusted from the model).

    Returns {"findings": [{a_says, a_source, b_says, b_source, explanation, severity}],
             "summary": str, "error": str | None}.
    """
    result = {"findings": [], "summary": "", "error": None}
    # A: sections of this file only, skipping tiny heading-only ones
    sections = [c for c in chunks if c.source == source and len(c.text.strip()) >= 40]
    if not sections:
        result["summary"] = "Nothing to audit."
        return result
    # B: number them like build_context does: "[1] citation\ntext"
    excerpts = "\n\n".join(f"[{i}] {c.citation}\n{c.text}" for i, c in enumerate(sections, 1))
    # C: one model call, safely (like check_idea's try/except around parse_json(llm(...)))
    messages = [{"role":"system", "content": AUDIT_PROMPT}, {"role":"user", "content": f"GDD excerpts:\n{excerpts}"}]
    try:
        data = parse_json(llm(messages))
    except Exception as exc:
        result["error"] = f"Audit failed: {exc}"
        return result

    # D: validate each finding
    seen = set()
    for f in data.get("findings", []):
        try:
            a = int (str(f.get("a")).strip("[]"))
            b = int (str(f.get("b")).strip("[]"))
        except ValueError:
            continue
        if a == b or not (1<=a<=len(sections)) or not (1<= b <= len(sections)):
            continue
        pair = frozenset((a,b))
        if pair in seen:
            continue
        seen.add(pair)
        severity = str(f.get("severity", "")).lower()
        if severity not in ("high", "low"):
            severity = "low"
        result["findings"].append({
            "a_says": str(f.get("a_says", "")),
            "a_source": sections[a - 1].citation,
            "b_says": str(f.get("b_says", "")),
            "b_source": sections[b-1].citation,
            "explanation": str(f.get("explanation", "")),
            "severity": severity,
        })
    result["summary"] = str(data.get("summary", ""))
    return result


def fix_for_finding(finding, keep, chunks, llm) -> dict:
    """keep="a": A is right, so rewrite B (and the other way round). Reuses propose_fix."""
    if keep not in ("a", "b"):
        return {"file": "", "before": "", "after": "", "reason": "", "error": "Choose which side to keep."}
    other = "b" if keep == "a" else "a"
    conflict = {"idea_says": finding[f"{keep}_says"],
                "gdd_says": finding[f"{other}_says"],
                "source": finding[f"{other}_source"]}
    return propose_fix(f"The GDD should say: {finding[f'{keep}_says']}", conflict, chunks, llm)