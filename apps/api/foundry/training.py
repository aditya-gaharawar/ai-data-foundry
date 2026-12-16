"""Convert a verified Foundry download into deterministic, auditable training shards."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .curriculum import render
from .trajectories import replay
from .verification import Task


def verified(row):
    payload = row["payload"]
    topic, language, level = payload["tags"]
    a, b, *extra = payload["operands"]
    if extra and (
        topic != "algebra" or len(extra) != 1 or type(extra[0]) is not int or not 1 <= extra[0] <= 100000000
    ):
        raise ValueError("Invalid equation constant")
    if type(a) is not int or type(b) is not int or not (1 <= a <= 9999 and 1 <= b <= 9999):
        raise ValueError("Invalid operands")
    task = Task(topic, a, b, *extra)
    if row["license_policy"].get("allowed_training_use") is not True:
        raise ValueError("Training permission required")
    if row["source_refs"][0].get("engine") != "verified.text@1":
        raise ValueError("Requires verified.text@1 records")
    if payload.get("variant", 0) not in (0, 1):
        raise ValueError("Unknown template")
    if payload["prompt"] != render(task, language, payload.get("variant", 0)) or not task.accepts(
        payload["response"]
    ):
        raise ValueError("Task re-verification failed")
    return task


def convert(row, kind):
    task = verified(row)
    data = row["payload"]
    prompt, answer = data["prompt"], data["response"]
    base = {"sample_id": row["sample_id"], "version_id": row["dataset_version_id"]}
    if kind == "trajectory":
        if task.topic != "inventory" or not replay(task, data.get("trajectory")):
            raise ValueError("Use an inventory-only recipe with replayable trajectories")
        return {**base, "instruction": prompt, "answer": answer, **data["trajectory"]}
    if kind == "sft":
        return {
            **base,
            "messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": answer}],
        }
    if kind == "reward":
        return {
            **base,
            "prompt": prompt,
            "ground_truth": answer,
            "verifier": {"topic": task.topic, "a": task.a, "b": task.b, "rhs": task.rhs},
        }
    if kind == "dpo":
        wrong = str(
            task.a + task.b
            if task.topic in {"multiplication", "motion", "geometry", "inventory"}
            else task.a * task.b
        )
        if task.accepts(wrong):
            wrong = str(int(answer) + 1)
        if task.accepts(wrong):
            raise ValueError("Ambiguous negative")
        return {
            **base,
            "prompt": prompt,
            "chosen": answer,
            "rejected": wrong,
            "rejection_reason": "incorrect integer result",
            "negative_source": "synthetic",
        }
    raise ValueError("Unsupported training format")


def export(
    source: Path, destination: Path, kind: str, sha256: str, shard_size: int = 1000, encoding: str = "jsonl"
):
    if encoding not in {"parquet", "jsonl"}:
        raise ValueError("Unsupported shard encoding")
    if not 1 <= shard_size <= 10000 or destination.exists():
        raise ValueError("Use a new destination and shard size from 1 to 10000")
    checksum = hashlib.sha256()
    shards = []
    batch = []
    seen = set()
    version = None
    with TemporaryDirectory(dir=destination.parent) as scratch:
        folder = Path(scratch)

        def flush():
            path = folder / f"part-{len(shards):05}.{encoding}"
            if encoding == "parquet":
                import pyarrow as pa
                import pyarrow.parquet as pq

                # Arrow infers empty structs for parameterless tool arguments.
                # Preserve heterogeneous action lists as canonical JSON.
                records = [
                    {**row, "steps": json.dumps(row["steps"], ensure_ascii=False)}
                    if kind == "trajectory"
                    else row
                    for row in batch
                ]
                pq.write_table(pa.Table.from_pylist(records), path, compression="zstd")
                content = path.read_bytes()
            else:
                content = b"".join((json.dumps(item, ensure_ascii=False) + "\n").encode() for item in batch)
                path.write_bytes(content)
            shards.append(
                {"path": path.name, "count": len(batch), "sha256": hashlib.sha256(content).hexdigest()}
            )
            batch.clear()

        with source.open("rb") as stream:
            for raw in stream:
                checksum.update(raw)
                item = convert(json.loads(raw), kind)
                if version is None:
                    version = item["version_id"]
                if item["version_id"] != version or item["sample_id"] in seen:
                    raise ValueError("Mixed versions or duplicate samples")
                seen.add(item["sample_id"])
                batch.append(item)
                if len(batch) == shard_size:
                    flush()
        if not seen or checksum.hexdigest() != sha256:
            raise ValueError("Empty or untrusted source")
        if batch:
            flush()
        report = {
            "format": kind,
            "encoding": encoding,
            "version_id": version,
            "source_sha256": sha256,
            "count": len(seen),
            "shards": shards,
        }
        (folder / "manifest.json").write_text(json.dumps(report, indent=2))
        folder.rename(destination)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--encoding", choices=["jsonl", "parquet"], default="jsonl")
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--kind", choices=["sft", "dpo", "reward", "trajectory"], required=True)
    parser.add_argument("--shard-size", type=int, default=1000)
    print(json.dumps(export(**vars(parser.parse_args()))))


if __name__ == "__main__":
    main()
