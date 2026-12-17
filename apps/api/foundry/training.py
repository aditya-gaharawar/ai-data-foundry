"""Convert a verified Foundry download into deterministic, auditable training shards."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .curriculum import render
from .identity import prompt_key
from .trajectories import replay
from .verification import Task


def verified(row):
    payload = row["payload"]
    if "content_hash" in row:
        canonical = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode()
        if hashlib.sha256(canonical).hexdigest() != row["content_hash"]:
            raise ValueError("Payload checksum mismatch")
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
    if payload["prompt"] != render(task, language, payload.get("variant", 0)) or not task.accepts(
        payload["response"]
    ):
        raise ValueError("Task re-verification failed")
    return task


def convert(row, kind):
    task = verified(row)
    data = row["payload"]
    prompt, answer = data["prompt"], data["response"]
    for field in ("sample_id", "dataset_version_id"):
        if not isinstance(row.get(field), str) or not row[field].strip():
            raise ValueError("Missing sample or version identity")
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


SPLITS = ("all", "train", "validation", "test")


def partition(payload):
    # Use the same answer-independent identity as holdout matching.
    key = prompt_key(payload)
    if not key:
        raise ValueError("Cannot partition an unidentified problem")
    bucket = int(key, 16) % 100
    return "train" if bucket < 80 else "validation" if bucket < 90 else "test"


def export(
    source: Path,
    destination: Path,
    kind: str,
    sha256: str,
    shard_size: int = 1000,
    encoding: str = "jsonl",
    split: str = "all",
):
    if split not in SPLITS:
        raise ValueError("Unsupported split")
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
                schema = None
                if kind == "reward":
                    # A shard without algebra still needs a nullable integer rhs.
                    verifier = pa.struct(
                        [("topic", pa.string()), ("a", pa.int64()), ("b", pa.int64()), ("rhs", pa.int64())]
                    )
                    schema = pa.schema(
                        [(k, pa.string()) for k in ("sample_id", "version_id", "prompt", "ground_truth")]
                        + [("verifier", verifier)]
                    )
                pq.write_table(pa.Table.from_pylist(records, schema=schema), path, compression="zstd")
                with path.open("rb") as stream:
                    shard_hash = hashlib.file_digest(stream, "sha256").hexdigest()
            else:
                content = b"".join((json.dumps(item, ensure_ascii=False) + "\n").encode() for item in batch)
                path.write_bytes(content)
                shard_hash = hashlib.sha256(content).hexdigest()
            shards.append({"path": path.name, "count": len(batch), "sha256": shard_hash})
            batch.clear()

        with source.open("rb") as stream:
            for raw in stream:
                checksum.update(raw)
                try:
                    row = json.loads(raw)
                    item = convert(row, kind)
                except (KeyError, IndexError, AttributeError, TypeError, ValueError) as exc:
                    raise ValueError(f"Invalid training record on line {len(seen) + 1}") from exc
                if version is None:
                    version = item["version_id"]
                if item["version_id"] != version or item["sample_id"] in seen:
                    raise ValueError("Mixed versions or duplicate samples")
                seen.add(item["sample_id"])
                if split != "all" and partition(row["payload"]) != split:
                    continue
                batch.append(item)
                if len(batch) == shard_size:
                    flush()
        if not seen or checksum.hexdigest() != sha256:
            raise ValueError("Empty or untrusted source")
        if batch:
            flush()
        if not shards:
            raise ValueError("Requested split is empty")
        report = {
            "format": kind,
            "encoding": encoding,
            "version_id": version,
            "source_sha256": sha256,
            "count": sum(part["count"] for part in shards),
            **(
                {"split": split, "partition": "prompt-key-mod100@1", "source_count": len(seen)}
                if split != "all"
                else {}
            ),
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
    parser.add_argument("--split", choices=SPLITS, default="all")
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--kind", choices=["sft", "dpo", "reward", "trajectory"], required=True)
    parser.add_argument("--shard-size", type=int, default=1000)
    print(json.dumps(export(**vars(parser.parse_args()))))


if __name__ == "__main__":
    main()
