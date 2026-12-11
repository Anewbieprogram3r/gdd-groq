"""Tests for lorekeeper/retriever.py (BM25 keyword search)."""

from lorekeeper.ingest import Chunk
from lorekeeper.retriever import make_retriever, tokenize

CHUNKS = [
    Chunk("Type B ghosts take more damage from ranged attacks.", "gdd.md", "Combat"),
    Chunk("Nancie drops Key #2 upon defeat.", "gdd.md", "Levels > Nancie"),
    Chunk("The Locked Room requires 2 keys to enter.", "gdd.md", "Levels > Locked Room"),
]


def test_finds_the_right_chunk():
    top_chunk, _ = make_retriever(CHUNKS).search("What does Nancie drop?", k=1)[0]
    assert top_chunk.location == "Levels > Nancie"


def test_search_is_case_insensitive():
    top_chunk, _ = make_retriever(CHUNKS).search("NANCIE", k=1)[0]
    assert top_chunk.location == "Levels > Nancie"


def test_no_match_returns_nothing():
    assert make_retriever(CHUNKS).search("multiplayer leaderboard", k=5) == []


def test_stopword_only_query_returns_nothing():
    assert make_retriever(CHUNKS).search("what is the", k=5) == []


def test_k_limits_results():
    results = make_retriever(CHUNKS).search("keys ghosts Nancie room", k=2)
    assert len(results) <= 2


def test_empty_knowledge_base_does_not_crash():
    """If docs/ is empty (e.g. all uploads cleared), searching must return [] not crash."""
    assert make_retriever([]).search("anything", k=5) == []


def test_tokenize_drops_stopwords_and_punctuation():
    assert tokenize("What is the Fire-Ghost's weakness?") == ["fire", "ghost", "s", "weakness"]
