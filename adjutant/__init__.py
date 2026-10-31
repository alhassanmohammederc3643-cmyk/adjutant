"""Adjutant: a memory-first core for a personal AI operator."""

from .backends import MemoryBackend, SQLiteBackend
from .calibration import evaluate_thresholds, recommend_threshold
from .embeddings import Embedder, FeatureHashEmbedder, cosine
from .memory import (
    ACTIVE,
    ARCHIVED,
    EPISODIC,
    FACT,
    MERGED,
    PREFERENCE,
    PROSPECTIVE,
    MemoryStore,
    Record,
)
from .prospective import ProspectiveMemory, Trigger
from .loop import EventBus

__version__ = "0.1.0"

__all__ = [
    "MemoryBackend",
    "SQLiteBackend",
    "evaluate_thresholds",
    "recommend_threshold",
    "Embedder",
    "FeatureHashEmbedder",
    "cosine",
    "MemoryStore",
    "Record",
    "ProspectiveMemory",
    "Trigger",
    "EventBus",
    "EPISODIC",
    "FACT",
    "PREFERENCE",
    "PROSPECTIVE",
    "ACTIVE",
    "MERGED",
    "ARCHIVED",
]
