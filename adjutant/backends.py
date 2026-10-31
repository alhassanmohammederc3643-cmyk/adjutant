"""Pluggable storage backends for MemoryStore.

A backend owns rows of (record_id, record-json). Implement MemoryBackend
and pass it to ``MemoryStore(backend=...)`` to run the same memory core on
SQLite today, or on Postgres, a graph store, or a vector database later,
with no changes to the core.
"""

from __future__ import annotations

import abc
import sqlite3


class MemoryBackend(abc.ABC):
    """Minimal key/value contract: the store serializes records itself."""

    @abc.abstractmethod
    def put(self, record_id: str, data: str) -> None: ...

    @abc.abstractmethod
    def get(self, record_id: str) -> str | None: ...

    @abc.abstractmethod
    def delete(self, record_id: str) -> None: ...

    @abc.abstractmethod
    def scan(self) -> list[tuple[str, str]]: ...

    def close(self) -> None:
        pass


class SQLiteBackend(MemoryBackend):
    """Default backend: one SQLite file, no server, trivially self-hosted."""

    def __init__(self, path: str = ":memory:"):
        self.conn = sqlite3.connect(path)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, data TEXT)"
        )

    def put(self, record_id: str, data: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO records (id, data) VALUES (?, ?)",
            (record_id, data),
        )
        self.conn.commit()

    def get(self, record_id: str) -> str | None:
        row = self.conn.execute(
            "SELECT data FROM records WHERE id = ?", (record_id,)
        ).fetchone()
        return row[0] if row else None

    def delete(self, record_id: str) -> None:
        self.conn.execute("DELETE FROM records WHERE id = ?", (record_id,))
        self.conn.commit()

    def scan(self) -> list[tuple[str, str]]:
        return list(self.conn.execute("SELECT id, data FROM records"))

    def close(self) -> None:
        self.conn.close()
