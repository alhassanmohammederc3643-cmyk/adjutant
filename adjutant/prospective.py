"""Prospective memory: records that fire on a trigger instead of waiting
to be asked.

Most memory layers only have retrospective recall ("what did we discuss
last week?") and effectively zero prospective recall ("when auth.py is
touched again, surface the OAuth blocker"). This module makes the
prospective case a first-class record type: a memory with an attached
trigger that fires when the condition is met.
"""

from __future__ import annotations

import time

from .memory import ARCHIVED, PROSPECTIVE

KEYWORD = "keyword"
SCHEDULE = "schedule"


class Trigger:
    """keyword: fires when every term appears in the event text.
    schedule: fires when the clock passes ``at`` (epoch seconds).
    one_shot defaults to True for schedules (fire once, stand down)
    and False for keywords (keep guarding until expired).
    """

    def __init__(self, type: str, terms=None, at: float | None = None,
                 expires_at: float | None = None, one_shot: bool | None = None):
        if type not in (KEYWORD, SCHEDULE):
            raise ValueError(f"unknown trigger type {type!r}, expected 'keyword' or 'schedule'")
        self.type = type
        self.terms = [t.lower() for t in (terms or [])]
        self.at = at
        self.expires_at = expires_at
        self.one_shot = (type == SCHEDULE) if one_shot is None else one_shot

    def to_dict(self) -> dict:
        return {"type": self.type, "terms": self.terms, "at": self.at,
                "expires_at": self.expires_at, "one_shot": self.one_shot}

    @classmethod
    def from_dict(cls, data: dict) -> "Trigger":
        return cls(data["type"], terms=data.get("terms"), at=data.get("at"),
                   expires_at=data.get("expires_at"), one_shot=data.get("one_shot"))

    def fires(self, text: str | None, now: float) -> bool:
        if self.type == KEYWORD:
            hay = (text or "").lower()
            return bool(self.terms) and all(term in hay for term in self.terms)
        if self.type == SCHEDULE:
            return self.at is not None and now >= self.at
        return False


class ProspectiveMemory:
    """A layer over a MemoryStore for records that act, not just recall."""

    def __init__(self, store):
        self.store = store

    def add(self, content: str, trigger: Trigger, metadata: dict | None = None,
            strength: float = 1.0, expires_at: float | None = None):
        trigger.expires_at = trigger.expires_at or expires_at
        return self.store.remember(
            PROSPECTIVE, content,
            metadata={"trigger": trigger.to_dict(), **(metadata or {})},
            strength=strength,
        )

    def check(self, text: str | None = None, now: float | None = None) -> list:
        """Call on every event or poll tick. Fires matching triggers;
        archives expired ones; one-shot triggers stand down after firing."""
        now = now if now is not None else time.time()
        fired = []
        for rec in self.store.all(status="active", kind=PROSPECTIVE):
            raw = rec.metadata.get("trigger")
            if not raw:
                continue
            trigger = Trigger.from_dict(raw)
            if trigger.expires_at and now > trigger.expires_at:
                rec.status = ARCHIVED
                self.store.save(rec)
                continue
            if trigger.fires(text, now):
                rec.strength = min(3.0, rec.strength + 0.5)
                rec.metadata["last_fired_at"] = now
                if trigger.one_shot:
                    rec.status = ARCHIVED
                self.store.save(rec)
                fired.append(rec)
        return fired
