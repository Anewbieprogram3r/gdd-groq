"""
Find the chunks most relevant to a question.

Two options, chosen with the RETRIEVER setting in .env:
- "bm25" (default): keyword search. No model download, works offline, fast.
- "embeddings": semantic search with sentence-transformers (same as the Day 4 lab).
  Needs `pip install sentence-transformers` and downloads a small model on first run.
"""

from __future__ import annotations

import re

from .ingest import Chunk

_WORD = re.compile(r"[a-z0-9]+")
_STOP = set(
    "a an and are as at be by can do does for from how i in is it its of on or "
    "that the this to was what when where which who why with you your me my".split()
)


def tokenize(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in _STOP]


class BM25Retriever:
    def __init__(self, chunks: list[Chunk]):
        from rank_bm25 import BM25Okapi

        self.chunks = chunks
        # include the citation so "day 5" or a heading name can match
        self.bm25 = BM25Okapi([tokenize(c.citation + " " + c.text) for c in chunks]) if chunks else None

    

    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        if self.bm25 is None:
            return []
        scores = self.bm25.get_scores(tokenize(query))
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return [(self.chunks[i], float(scores[i])) for i in ranked[:k] if scores[i] > 0]


class EmbeddingRetriever:
    def __init__(self, chunks: list[Chunk], model_name: str = "all-MiniLM-L6-v2"):
        import numpy as np
        from sentence_transformers import SentenceTransformer

        self.np = np
        self.chunks = chunks
        self.model = SentenceTransformer(model_name)
        self.vectors = self.model.encode(
            [c.text for c in chunks], normalize_embeddings=True, show_progress_bar=False
        )

    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        q = self.model.encode([query], normalize_embeddings=True)[0]
        scores = self.vectors @ q
        top = self.np.argsort(-scores)[:k]
        return [(self.chunks[i], float(scores[i])) for i in top]


def make_retriever(chunks: list[Chunk], kind: str = "bm25"):
    if kind == "embeddings":
        return EmbeddingRetriever(chunks)
    return BM25Retriever(chunks)
