"""
Tests for the GDD audit (lorekeeper/audit.py): find places where the GDD contradicts itself,
then suggest a safe fix for one of them.

The model is replaced by FakeLLM, so these run instantly without Ollama or Groq.

API:
    audit_gdd(chunks, llm, source) -> dict
        Audits ONE GDD file (chunks whose .source == source), so two different games are
        never compared with each other. Sections with under 40 characters of text
        (heading-only chunks) are skipped. The rest are numbered [1]..[n] in one prompt.

        The model replies with JSON:
            {"summary": "...",
             "findings": [{"a": 1, "b": 3, "a_says": "...", "b_says": "...",
                           "explanation": "...", "severity": "high" | "low"}]}

        Returns {"findings": [{"a_says", "a_source", "b_says", "b_source",
                               "explanation", "severity"}],
                 "summary": str, "error": str | None}
        - a_source / b_source are the cited chunks' .citation (filled in by the code)
        - a finding needs two DIFFERENT, REAL excerpt numbers, else it is dropped
          (numbers may arrive as 2, "2" or "[2]")
        - the same pair reported twice (1-3 and 3-1) is kept once
        - severity is "high" or "low" (anything else becomes "low")
        - nothing to audit -> no model call; bad JSON or a model error -> error, never raises

    fix_for_finding(finding, keep, chunks, llm) -> dict
        keep="a": section A is correct, so section B is rewritten to agree with it.
        keep="b": the other way round. Reuses ideas.propose_fix, so it returns
        {"file", "before", "after", "reason", "error"}; anything else for keep -> error.
"""

import json

from lorekeeper.audit import audit_gdd, fix_for_finding
from lorekeeper.ingest import Chunk

GDD = [
    Chunk("Combat", "gdd.md", "Combat"),   # heading-only: skipped
    Chunk("Enemies come in two kinds: Type A ghosts and Type B ghosts.", "gdd.md", "Combat > Enemies"),
    Chunk("The tutorial teaches melee and ranged attacks to new players.", "gdd.md", "Levels > Tutorial"),
    Chunk("Audio: Fire ghost scream, Water ghost scream, curry pot bubbling.", "gdd.md", "Audio Used"),
    Chunk("Lantern Tide has Type A crystals and a Storm Warden boss.", "other.md", "Overview"),
]
# After skipping the heading-only chunk, gdd.md is numbered:
#   [1] Combat > Enemies   [2] Levels > Tutorial   [3] Audio Used
ENEMIES, TUTORIAL, AUDIO = GDD[1], GDD[2], GDD[3]


class FakeLLM:
    """Pretends to be the model: returns a canned reply and remembers what it was sent."""

    def __init__(self, reply):
        self.reply = reply if isinstance(reply, str) else json.dumps(reply)
        self.calls = []

    def __call__(self, messages):
        self.calls.append(messages)
        return self.reply


def finding(a=1, b=3, severity="high"):
    return {"a": a, "b": b, "a_says": "Type A and Type B ghosts", "b_says": "Fire and Water ghosts",
            "explanation": "Ghost types are named differently.", "severity": severity}


def sent_text(llm):
    return " ".join(m["content"] for m in llm.calls[0])


# ---------- audit_gdd ----------

def test_only_the_chosen_file_is_sent_and_tiny_sections_are_skipped():
    llm = FakeLLM({"summary": "ok", "findings": []})
    audit_gdd(GDD, llm, "gdd.md")
    sent = sent_text(llm)
    assert ENEMIES.text in sent and AUDIO.text in sent
    assert "Lantern Tide" not in sent          # other game's file is never mixed in
    assert "[3]" in sent and "[4]" not in sent  # heading-only chunk wasn't numbered


def test_valid_finding_gets_both_citations():
    r = audit_gdd(GDD, FakeLLM({"summary": "1 issue", "findings": [finding()]}), "gdd.md")
    assert r["error"] is None
    assert r["summary"] == "1 issue"
    f = r["findings"][0]
    assert f["a_source"] == ENEMIES.citation
    assert f["b_source"] == AUDIO.citation
    assert f["a_says"] == "Type A and Type B ghosts"
    assert f["severity"] == "high"


def test_finding_comparing_a_section_with_itself_is_dropped():
    r = audit_gdd(GDD, FakeLLM({"summary": "", "findings": [finding(a=2, b=2)]}), "gdd.md")
    assert r["findings"] == []


def test_finding_with_made_up_excerpt_number_is_dropped():
    r = audit_gdd(GDD, FakeLLM({"summary": "", "findings": [finding(a=1, b=9)]}), "gdd.md")
    assert r["findings"] == []


def test_excerpt_numbers_given_as_text_are_accepted():
    r = audit_gdd(GDD, FakeLLM({"summary": "", "findings": [finding(a="1", b="[3]")]}), "gdd.md")
    assert len(r["findings"]) == 1
    assert r["findings"][0]["b_source"] == AUDIO.citation


def test_same_pair_reported_twice_is_kept_once():
    reply = {"summary": "", "findings": [finding(a=1, b=3), finding(a=3, b=1)]}
    assert len(audit_gdd(GDD, FakeLLM(reply), "gdd.md")["findings"]) == 1


def test_severity_is_normalised():
    reply = {"summary": "", "findings": [finding(a=1, b=3, severity="HIGH"),
                                         finding(a=1, b=2, severity="catastrophic")]}
    sev = [f["severity"] for f in audit_gdd(GDD, FakeLLM(reply), "gdd.md")["findings"]]
    assert sev == ["high", "low"]


def test_clean_gdd_has_no_findings():
    r = audit_gdd(GDD, FakeLLM({"summary": "No contradictions found.", "findings": []}), "gdd.md")
    assert r["findings"] == [] and r["error"] is None
    assert r["summary"] == "No contradictions found."


def test_bad_json_gives_error_not_crash():
    r = audit_gdd(GDD, FakeLLM("Sorry, I can't help with that."), "gdd.md")
    assert r["error"]
    assert r["findings"] == []


def test_model_failure_gives_error_not_crash():
    def broken_llm(messages):
        raise RuntimeError("429 rate limit")
    r = audit_gdd(GDD, broken_llm, "gdd.md")
    assert "429" in r["error"]
    assert r["findings"] == []


def test_unknown_file_means_no_model_call():
    llm = FakeLLM({"summary": "", "findings": []})
    r = audit_gdd(GDD, llm, "missing.md")
    assert llm.calls == []
    assert r["findings"] == [] and r["summary"]


# ---------- fix_for_finding ----------

def found():
    return audit_gdd(GDD, FakeLLM({"summary": "", "findings": [finding()]}), "gdd.md")["findings"][0]


def test_keep_a_rewrites_section_b():
    llm = FakeLLM({"before": "Fire ghost scream, Water ghost scream",
                   "after": "Type A ghost scream, Type B ghost scream", "reason": "Match Combat."})
    fix = fix_for_finding(found(), "a", GDD, llm)
    assert fix["error"] is None
    assert fix["file"] == "gdd.md"
    assert fix["before"] == "Fire ghost scream, Water ghost scream"   # real text from section B
    assert AUDIO.text in sent_text(llm)


def test_keep_b_rewrites_section_a():
    llm = FakeLLM({"before": "Type A ghosts and Type B ghosts",
                   "after": "Fire ghosts and Water ghosts", "reason": "Match Audio."})
    fix = fix_for_finding(found(), "b", GDD, llm)
    assert fix["error"] is None
    assert fix["before"] == "Type A ghosts and Type B ghosts"         # real text from section A
    assert ENEMIES.text in sent_text(llm)


def test_invalid_keep_gives_error_without_model_call():
    llm = FakeLLM({})
    fix = fix_for_finding(found(), "both", GDD, llm)
    assert fix["error"]
    assert llm.calls == []
