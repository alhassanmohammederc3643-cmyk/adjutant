import time

from adjutant import (
    ARCHIVED,
    EPISODIC,
    FACT,
    PROSPECTIVE,
    MemoryStore,
    ProspectiveMemory,
    Record,
    Trigger,
)


def test_near_duplicate_writes_merge_instead_of_piling_up():
    store = MemoryStore()
    store.remember(FACT, "Sarah prefers email over phone calls for scheduling")
    dup = store.remember(FACT, "Sarah prefers email over phone calls for scheduling")
    active = store.all(status="active", kind=FACT)
    assert len(active) == 1
    assert active[0].metadata["seen_count"] == 2
    assert active[0].strength > 1.0
    merged = store.all(status="merged")
    assert len(merged) == 1
    assert merged[0].supersedes == active[0].id


def test_decayed_episodic_memories_archive_but_survive():
    store = MemoryStore()
    now = time.time()
    rec = store.remember(EPISODIC, "Coffee with Amara at the Osu cafe")
    rec.last_accessed = now - 200 * 86400
    store.save(rec)
    result = store.sweep(now=now)
    assert result["archived"] == 1
    assert store.all(status="active", kind=EPISODIC) == []
    assert len(store.all(status=ARCHIVED)) == 1  # recoverable, not destroyed


def test_recall_ranks_and_strengthens():
    store = MemoryStore()
    store.remember(FACT, "Dahlin ships code on feature branches with reviewable PRs")
    store.remember(EPISODIC, "Went hiking at the Aburi botanical gardens")
    hits = store.recall("how does dahlin ship code?")
    assert hits
    assert "feature branches" in hits[0].content
    assert hits[0].strength > 1.0


def test_sweep_consolidates_duplicates_the_write_gate_missed():
    store = MemoryStore()
    store.remember(FACT, "Board meeting moved to Thursday 3pm")
    twin = Record(kind=FACT, content="Board meeting moved to Thursday 3pm",
                  embedding=store.embedder.embed(["Board meeting moved to Thursday 3pm"])[0])
    store.save(twin)
    assert len(store.all(status="active", kind=FACT)) == 2
    result = store.sweep()
    assert result["consolidated"] == 1
    assert len(store.all(status="active", kind=FACT)) == 1


def test_prospective_keyword_fires_on_matching_event():
    store = MemoryStore()
    pm = ProspectiveMemory(store)
    pm.add("Surface the OAuth blocker when auth.py is touched",
           Trigger("keyword", terms=["auth.py"]))
    assert pm.check(text="refactor of payments.py", now=1000.0) == []
    fired = pm.check(text="opening auth.py to fix the login flow", now=2000.0)
    assert len(fired) == 1
    assert "OAuth" in fired[0].content


def test_prospective_schedule_fires_once_then_stands_down():
    store = MemoryStore()
    pm = ProspectiveMemory(store)
    pm.add("Chase the venue about Friday's headcount",
           Trigger("schedule", at=5000.0, expires_at=9000.0))
    assert pm.check(now=4000.0) == []
    fired = pm.check(now=6000.0)
    assert len(fired) == 1
    assert pm.check(now=8000.0) == []  # one-shot: it did its job


def test_expired_prospective_archives_without_firing():
    store = MemoryStore()
    pm = ProspectiveMemory(store)
    pm.add("Follow up on the unpaid invoice",
           Trigger("schedule", at=5000.0, expires_at=6000.0))
    assert pm.check(now=7000.0) == []
    assert len(store.all(status=ARCHIVED)) == 1


def test_event_bus_fires_prospective_and_runs_handlers():
    store = MemoryStore()
    pm = ProspectiveMemory(store)
    pm.add("Surface the OAuth blocker", Trigger("keyword", terms=["auth.py"]))
    bus = __import__("adjutant").EventBus(prospective=pm)
    seen = []
    bus.on("email_received", lambda payload: seen.append(payload["subject"]))
    result = bus.emit("email_received",
                      {"subject": "re: the refactor", "text": "about auth.py again"})
    assert seen == ["re: the refactor"]
    assert result["fired_prospective"] == ["Surface the OAuth blocker"]
