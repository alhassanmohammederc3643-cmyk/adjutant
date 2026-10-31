"""Embedding interface plus a dependency-free default.

The default embedder hashes word uni/bi-grams into a fixed-size vector
(feature hashing), so deduplication and recall work with zero dependencies
and zero API keys. Swap in any embedder that implements
``embed(texts) -> list[list[float]]`` (sentence-transformers, OpenAI, ...);
the rest of the system only needs cosine similarity between vectors.
"""

from __future__ import annotations

import hashlib
import math
import re
from abc import ABC, abstractmethod

_TOKEN_RE = re.compile(r"[a-z0-9']+")


def _stable_hash(text: str) -> int:
    return int.from_bytes(
        hashlib.blake2b(text.encode("utf-8"), digest_size=8).digest(), "big"
    )


class Embedder(ABC):
    dim: int

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts, one L2-normalized vector each."""


class FeatureHashEmbedder(Embedder):
    """Hashing-trick embeddings over word uni/bi-grams. No model, no deps."""

    def __init__(self, dim: int = 256):
        self.dim = dim

    def _tokenize(self, text: str) -> list[str]:
        tokens = _TOKEN_RE.findall(text.lower())
        return tokens + [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            vec = [0.0] * self.dim
            for token in self._tokenize(text):
                idx = _stable_hash(token) % self.dim
                sign = 1.0 if _stable_hash(token + "#") % 2 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


def cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        raise ValueError("embedding dimension mismatch")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a)) or 1.0
    norm_b = math.sqrt(sum(x * x for x in b)) or 1.0
    return dot / (norm_a * norm_b)
