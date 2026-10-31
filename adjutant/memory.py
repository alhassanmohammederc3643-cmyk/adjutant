"""Layered, self-deduplicating, decaying memory store.

Four layers: episodic (what happened), fact (what is true), preference
(how to behave), prospective (what to do when X, see ``prospective.py``).

Design goals, in order:
- deduplicated: near-duplicate writes fold into one record instead of
  piling up, and every merge leaves an auditable trail
- self-improving: recall strengthens what matters; a periodic sweep
  archives what decayed to noise (never destroys it) and consolidates
  what grew fuzzy
- prospective: records with a trigger condition fire when the condition
  is met, instead of waiting to be asked
"""

from __future__ import annotations

import json
import math
import sqlite3
import time
import uuid
from dataclasses import asdict, dataclass, field

from .embeddings import FeatureHashEmbedder, cosine

EPISODIC = "episodic"
FACT = "fact"
PREFERENCE = "preference"
PROSPECTIVE = "prospective"

KINDS = (EPISODIC, FACT, PREFERENCE, PROSPECTIVE)

ACTIVE = "active"
MERGED = "merged"
ARCHIVED = "archived"

DAY = 86400.0


@dataclass
class Record:
    kind: str
    content: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    metadata: dict = field(default_factory=dict)
    strength: float = 1.0
    status: str = ACTIVE
    supersedes: str | None = None
    created_at: float = field(default_factory=time.time)
    last_accessed: float = field(default_factory=time.time)
    embedding: list = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, raw: str) -> "Record":
        return cls(**json.loads(raw))


class MemoryStore:
    """SQLite-backed store: one file, no server, trivial to self-host.

    Write-side dedup and read-side scoring are cheap local operations, so
    they can run on every event without an LLM in the loop.
    """

    HALF_LIFE_DAYS = 30.0
    ARCHIVE_THRESHOLD = 0.05
    CONSOLIDATE_THRESHOLD = 0.85

    def __init__(self, path: str = ":memory:", embedder=None, dedup_threshold: float = 0.92):
        self.conn = sqlite3.connect(path)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, data TEXT)"
        )
        self.embedder = embedder or FeatureHashEmbedder()
        self.dedup_threshold = dedup_threshold

    # ---- writing ---------------------------------------------------------

    def remember(self, kind: str, content: str, metadata: dict | None = None,
                 strength: float = 1.0) -> Record:
        """Store a memory. Near-duplicates merge into the original."""
        if kind not in KINDS:
            raise ValueError(f"unknown kind {kind!r}, expected one of {KINDS}")
        rec = Record(kind=kind, content=content,
                     metadata=dict(metadata or {}), strength=strength)
        rec.embedding = self.embedder.embed([content])[0]
        dup = self._nearest_duplicate(rec)
        if dup is not None:
            return self.merge(dup, rec)
        self.save(rec)
        return rec

    def save(self, rec: Record) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO records (id, data) VALUES (?, ?)",
            (rec.id, rec.to_json()),
        )
        self.conn.commit()

    def merge(self, old: Record, new: Record) -> Record:
        """Fold a repeat into its original: bump provenance and strength,
        keep the earliest timestamp, and leave an audit trail behind."""
        for key, value in old.metadata.items():
            new.metadata.setdefault(key, value)
        new.metadata["seen_count"] = old.metadata.get("seen_count", 1) + 1
        new.strength = min(3.0, old.strength + 0.25)
        new.created_at = old.created_at
        self.save(new)
        old.status = MERGED
        old.supersedes = new.id
        self.save(old)
        return new

    def _nearest_duplicate(self, rec: Record) -> Record | None:
        best, best_sim = None, 0.0
        for other in self.all(status=ACTIVE, kind=rec.kind):
            sim = cosine(rec.embedding, other.embedding)
            if sim > best_sim:
                best, best_sim = other, sim
        return best if best_sim >= self.dedup_threshold else None

    # ---- reading ---------------------------------------------------------

    def all(self, status: str | None = None, kind: str | None = None) -> list[Record]:
        records = []
        for (raw,) in self.conn.execute("SELECT data FROM records"):
            rec = Record.from_json(raw)
            if status and rec.status != status:
                continue
            if kind and rec.kind != kind:
                continue
            records.append(rec)
        return records

    def score(self, rec: Record, now: float | None = None) -> float:
        """Recency-decayed strength: importance halves every HALF_LIFE_DAYS
        of not being touched."""
        now = now if now is not None else time.time()
        age_days = max(0.0, (now - rec.last_accessed) / DAY)
        return rec.strength * math.pow(0.5, age_days / self.HALF_LIFE_DAYS)

    def recall(self, query: str, kind: str | None = None, limit: int = 5,
               now: float | None = None) -> list[Record]:
        """Rank active memories by similarity times decayed strength.
        Recall strengthens what it touches."""
        now = now if now is not None else time.time()
        q = self.embedder.embed([query])[0]
        scored = []
        for rec in self.all(status=ACTIVE, kind=kind):
            sim = cosine(q, rec.embedding)
            if sim <= 0.0:
                continue
            scored.append((sim * self.score(rec, now), rec))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        hits = [rec for _, rec in scored[:limit]]
        for rec in hits:
            rec.strength = min(3.0, rec.strength + 0.05)
            rec.last_accessed = now
            self.save(rec)
        return hits

    # ---- maintenance -----------------------------------------------------

    def sweep(self, now: float | None = None) -> dict:
        """Maintenance pass: archive decayed episodic noise, consolidate
        near-duplicates. Junk is archived, never destroyed."""
        now = now if now is not None else time.time()
        archived = 0
        for rec in self.all(status=ACTIVE):
            if rec.kind == EPISODIC and self.score(rec, now) < self.ARCHIVE_THRESHOLD:
                rec.status = ARCHIVED
                self.save(rec)
                archived += 1
        consolidated = 0
        by_kind: dict[str, list[Record]] = {}
        for rec in self.all(status=ACTIVE):
            by_kind.setdefault(rec.kind, []).append(rec)
        for group in by_kind.values():
            group.sort(key=lambda r: r.created_at)
            absorbed: set[str] = set()
            for i, older in enumerate(group):
                if older.id in absorbed:
                    continue
                for newer in group[i + 1:]:
                    if newer.id in absorbed:
                        continue
                    if cosine(older.embedding, newer.embedding) >= self.CONSOLIDATE_THRESHOLD:
                        self.merge(older, newer)
                        absorbed.add(older.id)
                        consolidated += 1
        self.conn.commit()
        return {"archived": archived, "consolidated": consolidated}
