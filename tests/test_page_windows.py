import json
from types import SimpleNamespace

import pytest
from foundry import sample_pages
from foundry.errors import Problem
from foundry.security import canonical, digest


@pytest.mark.parametrize(
    "offset,limit,expected",
    [(0, 10, [0]), (97, 10, [0, 1]), (100, 100, [1]), (200, 20, [2]), (201, 1, [])],
)
def test_page_fetches_only_overlapping_chunks(monkeypatch, offset, limit, expected):
    rows = [{"index": i} for i in range(201)]
    reads = []

    def read(index):
        reads.append(index)
        return b"".join(canonical(row) + b"\n" for row in rows[index * 100 : index * 100 + 100])

    monkeypatch.setattr(sample_pages, "read_artifact", read)
    manifest = {"sample_pages": {"rows_per_chunk": 100, "chunks": [0, 1, 2]}}
    version = SimpleNamespace(manifest=manifest, manifest_hash=digest(canonical(manifest)), sample_count=201)
    assert sample_pages.sample_page(version, offset, limit) == rows[offset : offset + limit]
    assert reads == expected
    manifest["sample_pages"]["rows_per_chunk"] = 1
    with pytest.raises(Problem) as error:
        sample_pages.sample_page(version, offset, limit)
    assert error.value.code == "MANIFEST_CORRUPT"
    assert reads == expected


def test_legacy_full_file_remains_readable(monkeypatch):
    manifest = {"data_artifact": "legacy"}
    version = SimpleNamespace(manifest=manifest, manifest_hash=digest(canonical(manifest)), sample_count=2)
    data = "\n".join(json.dumps({"id": i}) for i in range(2)).encode()
    monkeypatch.setattr(sample_pages, "read_artifact", lambda artifact: data)
    assert sample_pages.sample_page(version, 1, 1) == [{"id": 1}]
