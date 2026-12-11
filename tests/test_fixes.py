"""
Tests for suggesting a GDD fix for one conflict (propose_fix in lorekeeper/ideas.py).

    propose_fix(idea, conflict, chunks, llm) -> dict
        {"file": str, "before": str, "after": str, "reason": str, "error": str | None}

`conflict` is one item from check_idea(...)["conflicts"]: it has idea_says, gdd_says, source.
`chunks` is the knowledge base (list[Chunk]); the cited chunk is found by its citation.
The model proposes the edit; propose_fix checks it is safe to hand to apply_edit:
`before` must be text that really exists in the cited section.
"""

import json

from lorekeeper.ideas import propose_fix
from lorekeeper.ingest import Chunk

LOCKED = Chunk("The Locked Room requires 2 keys: Key #1 from the Bathroom, Key #2 from Nancie.",
               "gdd.md", "Levels > Locked Room")
COMBAT = Chunk("Type A ghosts take more damage from melee.", "gdd.md", "Combat")
CHUNKS = [LOCKED, COMBAT]

IDEA = "Add a third key hidden in the attic that opens the Locked Room."
CONFLICT = {"idea_says": "a third key", "gdd_says": "requires 2 keys", "source": LOCKED.citation}


class FakeLLM:
    def __init__(self, reply):
        self.reply = reply if isinstance(reply, str) else json.dumps(reply)
        self.calls = []

    def __call__(self, messages):
        self.calls.append(messages)
        return self.reply


def broken_llm(messages):
    raise ConnectionError("Ollama is not running")


GOOD = {"before": "requires 2 keys: Key #1 from the Bathroom, Key #2 from Nancie.",
        "after": "requires 3 keys: Key #1 from the Bathroom, Key #2 from Nancie, Key #3 from the attic.",
        "reason": "The idea adds a third key."}


def test_good_fix_is_returned():
    result = propose_fix(IDEA, CONFLICT, CHUNKS, FakeLLM(GOOD))

    assert result["error"] is None
    assert result["file"] == "gdd.md"
    assert result["before"] == GOOD["before"]
    assert result["after"] == GOOD["after"]
    assert result["reason"] == "The idea adds a third key."


def test_before_must_really_be_in_the_section():
    """The model must quote the GDD exactly, or apply_edit would fail (or edit the wrong spot)."""
    bad = dict(GOOD, before="needs two keys")          # paraphrase, not in the text
    result = propose_fix(IDEA, CONFLICT, CHUNKS, FakeLLM(bad))

    assert result["error"]
    assert result["before"] == "" and result["after"] == ""


def test_empty_or_unchanged_after_is_an_error():
    for after in ["", "   ", GOOD["before"]]:
        result = propose_fix(IDEA, CONFLICT, CHUNKS, FakeLLM(dict(GOOD, after=after)))
        assert result["error"], repr(after)


def test_missing_reason_defaults_to_empty():
    reply = {"before": GOOD["before"], "after": GOOD["after"]}
    assert propose_fix(IDEA, CONFLICT, CHUNKS, FakeLLM(reply))["reason"] == ""


def test_unknown_source_does_not_call_the_model():
    llm = FakeLLM(GOOD)
    conflict = dict(CONFLICT, source="other.md (Somewhere)")
    result = propose_fix(IDEA, conflict, CHUNKS, llm)

    assert result["error"]
    assert llm.calls == []


def test_non_json_reply_gives_friendly_error():
    result = propose_fix(IDEA, CONFLICT, CHUNKS, FakeLLM("Just change 2 to 3."))
    assert result["error"]


def test_model_down_gives_friendly_error():
    result = propose_fix(IDEA, CONFLICT, CHUNKS, broken_llm)
    assert "Ollama is not running" in result["error"]


def test_prompt_contains_idea_conflict_and_section_text():
    llm = FakeLLM(GOOD)
    propose_fix(IDEA, CONFLICT, CHUNKS, llm)

    messages = llm.calls[0]
    assert messages[0]["role"] == "system"
    assert "JSON" in messages[0]["content"]
    user_turn = messages[-1]["content"]
    assert IDEA in user_turn
    assert "requires 2 keys" in user_turn
    assert LOCKED.text in user_turn


# ---------- real-model quirks (seen live with qwen2.5:3b) ----------

SPACED = Chunk("#### Nancie\n\nReward:\n\n- Drops Key #2 upon defeat.\n\n- Together with Key #1, "
               "this unlocks the Locked Room.\n\nThe Owner’s Wife guards the shrine.",
               "gdd.md", "Levels > Nancie")
SPACED_CONFLICT = {"idea_says": "drop Key #1", "gdd_says": "Drops Key #2", "source": SPACED.citation}


def test_quote_with_missing_blank_lines_still_matches():
    """Models often drop blank lines / join wrapped lines. Match ignoring whitespace,
    and hand apply_edit the REAL text from the section."""
    reply = {"before": "Reward:\n- Drops Key #2 upon defeat.",
             "after": "Reward:\n- Drops Key #1 upon defeat."}
    result = propose_fix(IDEA, SPACED_CONFLICT, [SPACED], FakeLLM(reply))

    assert result["error"] is None
    assert result["before"] == "Reward:\n\n- Drops Key #2 upon defeat."   # exact text from the file
    assert result["before"] in SPACED.text


def test_straight_apostrophe_matches_curly_one():
    reply = {"before": "The Owner's Wife guards the shrine.",
             "after": "The Owner's Wife guards the attic."}
    result = propose_fix(IDEA, SPACED_CONFLICT, [SPACED], FakeLLM(reply))

    assert result["error"] is None
    assert result["before"] == "The Owner’s Wife guards the shrine."


def test_json_keys_with_stray_whitespace_are_accepted():
    """Seen live: {"before": "...", "\\nafter": "...", "\\nreason": "..."}"""
    reply = '{"before": "requires 2 keys", "\\nafter": "requires 3 keys", "\\nreason": "x"}'
    result = propose_fix(IDEA, CONFLICT, CHUNKS, FakeLLM(reply))

    assert result["error"] is None
    assert result["after"] == "requires 3 keys"
    assert result["reason"] == "x"
