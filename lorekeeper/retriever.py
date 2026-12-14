"""
Find the GDD chunks most relevant to a question (the "R" in RAG).

Two options, chosen with the RETRIEVER setting in .env:
- "bm25" (default): keyword search. No model download, works offline, fast, and
  good at exact game terms like "Type B", "Nancie" or "Locked Room".
- "embeddings": semantic search with sentence-transformers. Needs
  `pip install sentence-transformers` and downloads a small model on first run.

Both return a list of (chunk, score) pairs, best first.
"""

from __future__ import annotations

import re

from .ingest import Chunk

_WORD = re.compile(r"[a-z0-9]+")
# Very common words that would otherwise match everything.
_STOP = set(
    "a an and are as at be by can do does for from how i in is it its of on or "
    "that the this to was what when where which who why with you your me my".split()
)


def tokenize(text: str) -> list[str]:
    """Lowercase words and numbers, without stop words: "Who is Nancie?" -> ["nancie"]."""
    return [w for w in _WORD.findall(text.lower()) if w not in _STOP]


class BM25Retriever:
    """Keyword search over chunks with the BM25 ranking formula."""

    def __init__(self, chunks: list[Chunk]):
        """Index the chunks (text plus citation) for BM25 keyword search."""
        from rank_bm25 import BM25Okapi

        self.chunks = chunks
        # Index the citation too, so a heading name like "Locked Room" can match.
        # An empty knowledge base would crash BM25Okapi, so it gets no index.
        self.bm25 = BM25Okapi([tokenize(c.citation + " " + c.text) for c in chunks]) if chunks else None

    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        """Top `k` chunks for `query`. Chunks sharing no words with it are left out."""
        if self.bm25 is None:
            return []
        scores = self.bm25.get_scores(tokenize(query))
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return [(self.chunks[i], float(scores[i])) for i in ranked[:k] if scores[i] > 0]


class EmbeddingRetriever:
    """Semantic search: finds chunks with similar meaning even if the words differ."""

    def __init__(self, chunks: list[Chunk], model_name: str = "all-MiniLM-L6-v2"):
        """Embed every chunk once with a sentence-transformers model."""
        import numpy as np
        from sentence_transformers import SentenceTransformer

        self.np = np
        self.chunks = chunks
        self.model = SentenceTransformer(model_name)
        self.vectors = self.model.encode(
            [c.text for c in chunks], normalize_embeddings=True, show_progress_bar=False
        )

    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        """Top `k` chunks by cosine similarity to `query`."""
        q = self.model.encode([query], normalize_embeddings=True)[0]
        scores = self.vectors @ q
        top = self.np.argsort(-scores)[:k]
        return [(self.chunks[i], float(scores[i])) for i in top]


def make_retriever(chunks: list[Chunk], kind: str = "bm25"):
    """Build the retriever named by `kind` ("bm25" or "embeddings")."""
    if kind == "embeddings":
        return EmbeddingRetriever(chunks)
    return BM25Retriever(chunks)
