"""
Tests for the DESIGN half of the idea review (check_idea in lorekeeper/ideas.py).

check_idea now also returns:
    result["design"] = {
        "decision": "accept" | "revise" | "reject" | "unclear",
        "reasons":  [{"reason": str, "source": str}],   # each backed by a real excerpt
        "revised_idea": str,                             # only for "revise"
    }

The model replies with an extra "design" object, e.g.
    {"verdict": ..., "conflicts": [...], ...,
     "design": {"decision": "reject",
                "reasons": [{"reason": "Out of scope", "excerpt": 2}],
                "revised_idea": ""}}
"""

import json

import pytest

from lorekeeper.ideas import check_idea
from lorekeeper.ingest import Chunk
from lorekeeper.retriever import make_retriever

GDD = [
    Chunk("A full run takes 10-15 minutes. Single-player only, built by a student team in one semester.",
          "gdd.md", "Scope"),
    Chunk("Pillars: horror comedy, hawker-centre culture, quick tactical combat with melee and ranged ghosts.",
          "gdd.md", "Pillars"),
    Chunk("The Locked Room requires 2 keys: Key #1 from the Bathroom, Key #2 from Nancie.",
          "gdd.md", "Levels > Locked Room"),
]
IDEA = "Add online multiplayer co-op ghost combat for up to 4 players."


@pytest.fixture
def retriever():
    return make_retriever(GDD)


class FakeLLM:
    def __init__(self, reply):
        self.reply = reply if isinstance(reply, str) else json.dumps(reply)
        self.calls = []

    def __call__(self, messages):
        self.calls.append(messages)
        return self.reply


def reply_with(design, verdict="consistent", conflicts=None):
    return FakeLLM({"verdict": verdict, "summary": "s", "conflicts": conflicts or [],
                    "new_elements": [], "design": design})


def test_reject_with_cited_reason(retriever):
    llm = reply_with({"decision": "reject",
                      "reasons": [{"reason": "Single-player, 10-15 min scope", "excerpt": 1}],
                      "revised_idea": ""})
    design = check_idea(IDEA, retriever, llm)["design"]

    assert design["decision"] == "reject"
    assert design["reasons"][0]["reason"] == "Single-player, 10-15 min scope"
    assert design["reasons"][0]["source"].startswith("gdd.md (")


def test_reasons_with_made_up_excerpts_are_dropped(retriever):
    llm = reply_with({"decision": "revise",
                      "reasons": [{"reason": "real", "excerpt": 1}, {"reason": "invented", "excerpt": 99}],
                      "revised_idea": "x"})
    reasons = check_idea(IDEA, retriever, llm)["design"]["reasons"]

    assert [r["reason"] for r in reasons] == ["real"]


def test_excerpt_as_text_counts_for_reasons_too(retriever):
    llm = reply_with({"decision": "reject",
                      "reasons": [{"reason": "scope", "excerpt": "[1]"}], "revised_idea": ""})
    assert check_idea(IDEA, retriever, llm)["design"]["decision"] == "reject"


def test_reject_without_any_valid_reason_becomes_revise(retriever):
    """Rejecting someone's idea needs evidence from the GDD."""
    llm = reply_with({"decision": "reject", "reasons": [{"reason": "I don't like it", "excerpt": 99}],
                      "revised_idea": "Make it single-player."})
    assert check_idea(IDEA, retriever, llm)["design"]["decision"] == "revise"


def test_revise_keeps_the_rewritten_idea(retriever):
    llm = reply_with({"decision": "revise", "reasons": [{"reason": "scope", "excerpt": 1}],
                      "revised_idea": "Add a local ghost-summoning ally that fights beside Ming."})
    design = check_idea(IDEA, retriever, llm)["design"]

    assert design["decision"] == "revise"
    assert design["revised_idea"] == "Add a local ghost-summoning ally that fights beside Ming."


def test_accept_has_no_rewritten_idea(retriever):
    llm = reply_with({"decision": "accept", "reasons": [{"reason": "fits pillars", "excerpt": 2}],
                      "revised_idea": "something"})
    design = check_idea(IDEA, retriever, llm)["design"]

    assert design["decision"] == "accept"
    assert design["revised_idea"] == ""


def test_idea_with_lore_conflicts_cannot_be_accepted(retriever):
    llm = reply_with({"decision": "accept", "reasons": [], "revised_idea": ""},
                     verdict="conflicts",
                     conflicts=[{"idea_says": "3 keys", "gdd_says": "2 keys", "excerpt": 1}])
    result = check_idea("Locked Room needs 3 keys.", retriever, llm)

    assert result["verdict"] == "conflicts"
    assert result["design"]["decision"] == "revise"


def test_unknown_decision_becomes_unclear(retriever):
    llm = reply_with({"decision": "maybe??", "reasons": [], "revised_idea": ""})
    assert check_idea(IDEA, retriever, llm)["design"]["decision"] == "unclear"


def test_missing_design_gets_safe_defaults(retriever):
    llm = FakeLLM({"verdict": "consistent", "summary": "s", "conflicts": [], "new_elements": []})
    design = check_idea(IDEA, retriever, llm)["design"]

    assert design == {"decision": "unclear", "reasons": [], "revised_idea": ""}


def test_no_hits_still_has_design_defaults(retriever):
    design = check_idea("zzz qqq xyzzy", retriever, FakeLLM({}))["design"]
    assert design["decision"] == "unclear"


def test_prompt_asks_for_design_review(retriever):
    llm = reply_with({"decision": "accept", "reasons": [], "revised_idea": ""})
    check_idea(IDEA, retriever, llm)
    system = llm.calls[0][0]["content"].lower()

    for word in ["accept", "revise", "reject", "pillars", "scope"]:
        assert word in system
