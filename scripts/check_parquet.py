"""Exercise the optional Arrow runtime against real generated records."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pyarrow.parquet as pq
from foundry.curriculum import Curriculum, generate
from foundry.training import convert, export


def check(folder: Path, kind: str):
    plan = Curriculum(
        topics={"inventory": 1} if kind == "trajectory" else {"addition": 1, "algebra": 1}, wording="varied"
    )
    rows = [
        {
            "sample_id": str(i),
            "dataset_version_id": "v",
            "payload": payload,
            "license_policy": {"allowed_training_use": True},
            "source_refs": [{"engine": "verified.text@1"}],
        }
        for i, payload in enumerate(generate(plan, 8, 17))
    ]
    source = folder / "input"
    source.write_text("".join(json.dumps(row) + "\n" for row in rows))
    report = export(
        source, folder / kind, kind, hashlib.sha256(source.read_bytes()).hexdigest(), 1, "parquet"
    )
    paths = [folder / kind / shard["path"] for shard in report["shards"]]
    if any(pq.read_schema(p) != pq.read_schema(paths[0]) for p in paths):
        raise ValueError("Inconsistent schemas across shards")
    result = pq.read_table(paths).to_pylist()
    if kind == "trajectory":
        for record in result:
            record["steps"] = json.loads(record["steps"])
    if result != [convert(row, kind) for row in rows]:
        raise ValueError(f"Parquet round trip failed for {kind}")
    print("Parquet round trip passed", kind, len(result))


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        for kind in ("reward", "sft", "dpo", "trajectory"):
            check(Path(temp), kind)
