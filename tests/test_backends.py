from adjutant import FACT, MemoryBackend, MemoryStore, SQLiteBackend


class DictBackend(MemoryBackend):
    def __init__(self):
        self.rows = {}

    def put(self, record_id, data):
        self.rows[record_id] = data

    def get(self, record_id):
        return self.rows.get(record_id)

    def delete(self, record_id):
        self.rows.pop(record_id, None)

    def scan(self):
        return list(self.rows.items())


def test_memory_store_runs_on_a_custom_backend():
    backend = DictBackend()
    store = MemoryStore(backend=backend)
    store.remember(FACT, "Dahlin ships code on feature branches")
    hits = store.recall("feature branches")
    assert hits
    assert "feature branches" in hits[0].content
    assert len(backend.rows) == 1


def test_sqlite_backend_persists_across_connections(tmp_path):
    path = str(tmp_path / "mem.db")
    store = MemoryStore(path=path)
    store.remember(FACT, "Board meets Thursdays")
    store.close()
    reopened = MemoryStore(path=path)
    records = reopened.all(kind=FACT)
    assert len(records) == 1
    assert records[0].content == "Board meets Thursdays"
