"""Event-driven loop skeleton.

Sources (webhook receivers, smart pollers, schedulers) emit events; the
bus fans each event out to registered handlers and gives prospective
memory a chance to fire on every event. The operator's rule is built in
at the seam: a handler flagged ``requires_approval=True`` has its outcome
marked as a proposal for the user instead of a completed action.
"""

from __future__ import annotations


class EventBus:
    def __init__(self, prospective=None):
        self.prospective = prospective
        self._handlers: dict = {}

    def on(self, event_type: str, handler, requires_approval: bool = False):
        self._handlers.setdefault(event_type, []).append((handler, requires_approval))
        return handler

    def emit(self, event_type: str, payload=None, now: float | None = None) -> dict:
        payload = payload or {}
        text = payload.get("text") if isinstance(payload, dict) else str(payload or "")
        fired = []
        if self.prospective is not None:
            fired = self.prospective.check(text=text, now=now)
        results = {"fired_prospective": [rec.content for rec in fired], "handlers": []}
        for handler, requires_approval in self._handlers.get(event_type, []):
            outcome = handler(payload)
            results["handlers"].append({
                "handler": getattr(handler, "__name__", str(handler)),
                "requires_approval": requires_approval,
                "outcome": outcome,
            })
        return results
