# Adjutant

A memory-first core for a personal AI operator. Apache-2.0. Self-hostable, zero runtime dependencies.

**The bet:** the agent loop and the integrations are commodities. The moat is memory done right. So v0 starts where it is hardest: a memory layer that deduplicates itself, decays junk without losing gold, consolidates as it learns, and, the piece most memory layers are missing, remembers **prospectively**: memories that fire on a trigger instead of waiting to be asked.

## Quickstart

```python
from adjutant import MemoryStore, ProspectiveMemory, Trigger

store = MemoryStore("memory.db")
pm = ProspectiveMemory(store)

store.remember("fact", "Dahlin prefers feature branches and reviewable PRs")
pm.add("Chase the venue about Friday's headcount", Trigger("schedule", at=1764547200))

# on every event or poll tick:
fired = pm.check(text="new email: re: auth.py refactor")   # what fired?
hits = store.recall("how should we ship code?")            # what's relevant?
store.sweep()                                              # archive junk, consolidate dupes
```

## Architecture

- `memory.py` — four layers (episodic / fact / preference / prospective), dedup-on-write with a merge audit trail, recency-decayed strength, and a sweep pass that archives decayed episodic noise and consolidates near-duplicates.
- `prospective.py` — keyword and schedule triggers with one-shot and expiry semantics. Inspired by ProMem (arXiv:2601.04463) and PASK (arXiv:2604.08000), which formalize the prospective-recall gap.
- `embeddings.py` — pluggable embedder interface; a dependency-free feature-hashing default so dedup and recall work with no model and no API key.
- `backends.py` — storage SPI: implement `MemoryBackend` (put / get / delete / scan) and the same core runs on SQLite (default), Postgres, a graph store, or a vector DB.
- `calibration.py` — dedup thresholds are calibrated, not guessed: precision / recall / F1 per threshold over pairs you label. CLI: `python -m scripts.calibrate_dedup`.
- `loop.py` — event-bus skeleton: sources fan events out to handlers, prospective memory gets a chance to fire on every event, and handlers can be flagged `requires_approval` so irreversible actions surface as proposals, never silent executions.

## Design decisions

- **SQLite first.** One file, no server, trivial to self-host. Postgres and graph backends arrive as pluggable backends, not rewrites.
- **Merges are never silent.** Every dedup and consolidation leaves an auditable trail (`status=merged`, `supersedes=`), so you can always ask what a memory used to be.
- **Decay archives, never destroys.** Gold is recoverable; junk gets out of the way.
- **No LLM in the loop for memory operations.** Dedup, decay, and consolidation are cheap local operations so they can run on every event.

## Roadmap (the four pillars)

- [x] Memory core v0: layers, dedup, decay, consolidation, prospective recall
- [x] Memory-backend SPI (SQLite default) and a dedup threshold calibration harness
- [ ] Consolidation summaries (optional local-LLM pass), graph and vector memory backends, voice/style learning from a single sample
- [ ] Proactive 24/7 loop: webhook receivers, smart pollers, approval-gated actions
- [ ] Integration orchestration layer with a provider SPI (Gmail, Calendar, Notion, Slack, ...)
- [ ] Skill packs, multi-agent swarms, domain operators (sales, research, ops, investing)
- [ ] Docker self-host bundle, plugin marketplace

## Contributing and license

PRs welcome. Apache-2.0, see [LICENSE](LICENSE).
