import pandas as pd
import pytest

pytest.importorskip("elasticsearch")

from immoscope.jobs import index_es  # noqa: E402


class FakeIndices:
    def __init__(self, es):
        self.es = es

    def exists(self, index):
        return index in self.es.docs

    def delete(self, index):  # comme Elasticsearch : l'index sort aussi de ses alias
        self.es.docs.pop(index, None)
        for members in self.es.aliases.values():
            if index in members:
                members.remove(index)

    def create(self, index, **_):
        self.es.docs[index] = []

    def put_settings(self, **_):
        pass

    def refresh(self, **_):
        pass

    def exists_alias(self, name):
        return name in self.es.aliases

    def get_alias(self, name):
        return {i: {} for i in self.es.aliases.get(name, [])}

    def update_aliases(self, actions):
        for a in actions:
            (op, spec), = a.items()
            idx = self.es.aliases.setdefault(spec["alias"], [])
            if op == "add" and spec["index"] not in idx:
                idx.append(spec["index"])
            elif op == "add":
                continue
            else:
                idx.remove(spec["index"])

    def get(self, index):
        prefix = index.rstrip("*")
        return {i: {} for i in self.es.docs if i.startswith(prefix)}


class FakeES:
    def __init__(self):
        self.docs, self.aliases = {}, {}
        self.indices = FakeIndices(self)

    def count(self, index):
        return {"count": len(self.docs[index])}


@pytest.fixture
def es(monkeypatch):
    fake = FakeES()

    def bulk(client, actions, **_):
        for a in actions:
            fake.docs[a["_index"]].append(a["_source"])
        return len(fake.docs), []

    monkeypatch.setattr("elasticsearch.helpers.bulk", bulk)
    return fake


def publish(es, dv, n=3):
    df = pd.DataFrame({"code_insee": [str(i) for i in range(n)]})
    return index_es.publish(es, "communes", dv, df, {}, lambda r: r["code_insee"])


def test_rerun_same_date_replaces_index_without_duplicates(es):
    assert publish(es, "2026-12-22") == 3
    assert publish(es, "2026-12-22") == 3
    assert es.aliases["immoscope-communes"] == ["immoscope-communes-2026-12-22"]


def test_backfill_of_past_date_keeps_alias_on_latest_version(es):
    publish(es, "2026-12-22")
    publish(es, "2026-12-20")
    assert es.aliases["immoscope-communes"] == ["immoscope-communes-2026-12-22"]
    assert "immoscope-communes-2026-12-20" in es.docs
    publish(es, "2026-12-23")
    assert es.aliases["immoscope-communes"] == ["immoscope-communes-2026-12-23"]
