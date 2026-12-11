"""
Tests for the idea workshop (lorekeeper/ideas.py).

The model is replaced by FakeLLM, so these tests run instantly without Ollama or Groq.
A real model is only needed when you try the feature in the app.

The model function ("llm") has this shape everywhere in ideas.py:
    llm(messages: list[dict]) -> str        # returns the model's raw reply text
"""

import json

import pytest

from lorekeeper.ideas import check_idea, parse_json
from lorekeeper.ingest import Chunk
from lorekeeper.retriever import make_retriever

GDD = [
    Chunk("The Locked Room requires 2 keys: Key #1 from the Bathroom, Key #2 from Nancie.",
          "gdd.md", "Levels > Locked Room"),
    Chunk("Type A ghosts take more damage from melee. Type B ghosts take more damage from ranged.",
          "gdd.md", "Combat"),
    Chunk("Nancie, Hei Bang's wife, is the miniboss in the Master Bedroom and drops Key #2.",
          "gdd.md", "Levels > Nancie"),
]


@pytest.fixture
def retriever():
    return make_retriever(GDD)


class FakeLLM:
    """Pretends to be the model: returns a canned reply and remembers what it was sent."""

    def __init__(self, reply):
        self.reply = reply if isinstance(reply, str) else json.dumps(reply)
        self.calls = []

    def __call__(self, messages):
        self.calls.append(messages)
        return self.reply


def broken_llm(messages):
    raise ConnectionError("Ollama is not running")


# ---------- parse_json: getting JSON out of a model reply ----------

def test_parse_plain_json():
    assert parse_json('{"verdict": "consistent"}') == {"verdict": "consistent"}


def test_parse_json_inside_code_fence():
    assert parse_json('```json\n{"verdict": "conflicts"}\n```') == {"verdict": "conflicts"}


def test_parse_json_with_chatter_around_it():
    raw = 'Sure! Here is my review:\n{"verdict": "unclear"}\nHope this helps.'
    assert parse_json(raw) == {"verdict": "unclear"}


def test_parse_json_rejects_non_json():
    with pytest.raises(ValueError):
        parse_json("I think the idea is fine.")


# ---------- check_idea ----------

IDEA = "Add a third key hidden in the attic that opens the Locked Room."


def test_consistent_idea(retriever):
    llm = FakeLLM({"verdict": "consistent", "summary": "Fits the GDD.",
                   "conflicts": [], "new_elements": []})
    result = check_idea("Nancie should have a sweeping melee attack.", retriever, llm)

    assert result["verdict"] == "consistent"
    assert result["conflicts"] == []
    assert result["error"] is None


def test_conflict_gets_a_real_citation(retriever):
    llm = FakeLLM({"verdict": "conflicts", "summary": "Needs 3 keys, GDD says 2.",
                   "conflicts": [{"idea_says": "a third key",
                                  "gdd_says": "requires 2 keys", "excerpt": 1}],
                   "new_elements": ["an attic"]})
    result = check_idea(IDEA, retriever, llm)

    assert result["verdict"] == "conflicts"
    conflict = result["conflicts"][0]
    assert conflict["gdd_says"] == "requires 2 keys"
    # excerpt number 1 must be turned into the citation of the 1st retrieved section
    assert conflict["source"].startswith("gdd.md (")
    assert result["new_elements"] == ["an attic"]


def test_conflict_with_made_up_excerpt_number_is_dropped(retriever):
    """The model must not be able to invent evidence."""
    llm = FakeLLM({"verdict": "conflicts", "summary": "x",
                   "conflicts": [{"idea_says": "a", "gdd_says": "b", "excerpt": 99}],
                   "new_elements": []})
    result = check_idea(IDEA, retriever, llm)

    assert result["conflicts"] == []
    assert result["verdict"] == "unclear"      # claimed a conflict it couldn't back up


def test_unknown_verdict_becomes_unclear(retriever):
    llm = FakeLLM({"verdict": "totally fine!!", "summary": "x", "conflicts": [], "new_elements": []})
    assert check_idea(IDEA, retriever, llm)["verdict"] == "unclear"


def test_missing_fields_get_safe_defaults(retriever):
    result = check_idea(IDEA, retriever, FakeLLM({"verdict": "consistent"}))

    assert result["summary"] == ""
    assert result["conflicts"] == []
    assert result["new_elements"] == []


def test_non_json_reply_gives_friendly_error(retriever):
    result = check_idea(IDEA, retriever, FakeLLM("The idea looks great to me!"))

    assert result["verdict"] == "unclear"
    assert result["error"]                       # some message for the user, not a crash


def test_model_down_gives_friendly_error(retriever):
    result = check_idea(IDEA, retriever, broken_llm)

    assert result["verdict"] == "unclear"
    assert "Ollama is not running" in result["error"]


def test_unrelated_idea_does_not_call_the_model(retriever):
    llm = FakeLLM({"verdict": "consistent"})
    result = check_idea("zzz qqq xyzzy", retriever, llm)

    assert result["verdict"] == "unclear"
    assert llm.calls == []                       # nothing in the GDD to compare against


def test_prompt_contains_idea_and_numbered_excerpts(retriever):
    llm = FakeLLM({"verdict": "consistent"})
    check_idea(IDEA, retriever, llm)

    messages = llm.calls[0]
    assert messages[0]["role"] == "system"
    assert "JSON" in messages[0]["content"]
    user_turn = messages[-1]["content"]
    assert IDEA in user_turn
    assert "[1]" in user_turn
    assert "Locked Room requires 2 keys" in user_turn


def test_excerpt_number_given_as_text_still_counts(retriever):
    """Real models often write "excerpt": "1" or "[1]" instead of the number 1."""
    for excerpt in ["1", "[1]", " 1 "]:
        llm = FakeLLM({"verdict": "conflicts", "summary": "x",
                       "conflicts": [{"idea_says": "a", "gdd_says": "b", "excerpt": excerpt}],
                       "new_elements": []})
        result = check_idea(IDEA, retriever, llm)

        assert result["verdict"] == "conflicts", excerpt
        assert result["conflicts"][0]["source"].startswith("gdd.md (")
