"""Dedup threshold calibration harness.

The dependency-free hash embedder is a stand-in for a real model; its
similarity distribution shifts with the text domain, so thresholds should
be calibrated against labeled pairs, not guessed. This harness scores
candidate thresholds against pairs you label yourself: paraphrases of the
same fact (should merge, label 1) versus unrelated pairs (should not,
label 0), and reports precision, recall and F1 per threshold.
"""

from __future__ import annotations

from .embeddings import Embedder, cosine

DEFAULT_THRESHOLDS = [round(0.05 * i, 2) for i in range(21)]


def evaluate_thresholds(pairs, embedder: Embedder, thresholds=None) -> list[dict]:
    """pairs: iterable of (text_a, text_b, label), label True = same fact.

    Returns one row per threshold: {threshold, precision, recall, f1}.
    """
    thresholds = thresholds if thresholds is not None else list(DEFAULT_THRESHOLDS)
    cache: dict[str, list[float]] = {}

    def emb(text: str) -> list[float]:
        if text not in cache:
            cache[text] = embedder.embed([text])[0]
        return cache[text]

    sims = [(cosine(emb(a), emb(b)), bool(label)) for a, b, label in pairs]
    rows = []
    for t in thresholds:
        tp = sum(1 for sim, label in sims if sim >= t and label)
        fp = sum(1 for sim, label in sims if sim >= t and not label)
        fn = sum(1 for sim, label in sims if sim < t and label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        rows.append({"threshold": t, "precision": precision, "recall": recall, "f1": f1})
    return rows


def recommend_threshold(pairs, embedder: Embedder, thresholds=None) -> float:
    """The highest threshold with the best F1 (ties favor precision)."""
    rows = evaluate_thresholds(pairs, embedder, thresholds)
    return max(rows, key=lambda r: (r["f1"], r["threshold"]))["threshold"]
