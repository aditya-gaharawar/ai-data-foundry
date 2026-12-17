import hashlib
import json

import pytest
from foundry.curriculum import Curriculum, generate, render
from foundry.training import export, partition
from foundry.verification import Task


def records():
    for i, payload in enumerate(generate(Curriculum(wording="varied"), 120, 17)):
        yield {
            "sample_id": str(i),
            "dataset_version_id": "ver_01",
            "payload": payload,
            "license_policy": {"allowed_training_use": True},
            "source_refs": [{"engine": "verified.text@1"}],
        }


def write(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_disjoint_splits_and_stable_translation(tmp_path):
    rows = list(records())
    path = tmp_path / "source"
    checksum = write(path, rows)
    seen = set()
    for split in ("train", "validation", "test"):
        folder = tmp_path / split
        report = export(path, folder, "sft", checksum, 7, split=split)
        ids = {
            json.loads(line)["sample_id"]
            for shard in report["shards"]
            for line in (folder / shard["path"]).read_text().splitlines()
        }
        assert ids and report["count"] == len(ids) and not ids & seen
        seen.update(ids)
        for key in ids:
            payload = rows[int(key)]["payload"]
            task = Task(payload["tags"][0], *payload["operands"])
            for lang in ("en", "hi", "hinglish"):
                assert partition({"prompt": render(task, lang, 3)}) == split
    assert seen == {row["sample_id"] for row in rows}


@pytest.mark.parametrize(
    "change",
    [
        {"sample_id": None},
        {"dataset_version_id": ""},
        {"content_hash": "0" * 64},
        {"license_policy": {}},
        {"source_refs": []},
    ],
)
def test_reject_invalid_rows_even_outside_split(tmp_path, change):
    rows = list(records())
    excluded = next(row for row in reversed(rows) if partition(row["payload"]) != "train")
    excluded.update(change)
    source = tmp_path / "in"
    checksum = write(source, rows)
    with pytest.raises(ValueError, match="Invalid training record"):
        export(source, tmp_path / "out", "reward", checksum, 1, split="train")
    assert list(tmp_path.iterdir()) == [source]


def test_empty_split_is_not_published(tmp_path):
    row = next(row for row in records() if partition(row["payload"]) == "train")
    source = tmp_path / "input"
    with pytest.raises(ValueError, match="split is empty"):
        export(source, tmp_path / "out", "dpo", write(source, [row]), split="test")
    assert not (tmp_path / "out").exists()
