"""Prepare paired SFT trials and aggregate offline Batch or operator-hosted results."""

import argparse
import asyncio
import hashlib
import json
import os
import random
import re
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from statistics import quantiles
from tempfile import TemporaryDirectory

import httpx
from benchmark_answers import cases
from foundry.curriculum import Curriculum, generate
from foundry.training import partition
from foundry.verification import Task

SYSTEM = "Solve the problem. Reply with just the integer using digits 0-9, without units or explanation."


def messages(prompt):
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]


def key(model, prompt):
    return hashlib.sha256(json.dumps([model, SYSTEM, prompt], ensure_ascii=False).encode()).hexdigest()


GSM_SHA256 = "3730d312f6e3440559ace48831e51066acaca737f6eabec99bccb9e4b3c39d14"


@dataclass(frozen=True)
class Reference:
    answer: str
    topic = "gsm8k"

    def accepts(self, value):
        return value == self.answer


def questions(model, gsm8k=None):
    if gsm8k is not None:
        with gsm8k.open("rb") as stream:
            content = stream.read(749739)
        if hashlib.sha256(content).hexdigest() != GSM_SHA256:
            raise ValueError("Unexpected GSM8K test file")
        for line in content.splitlines():
            item = json.loads(line)
            prompt = item["question"]
            answer = str(int(item["answer"].rsplit("#### ", 1)[1].replace(",", "")))
            yield key(model, prompt), "en", Reference(answer), prompt
        return
    for lang, task, prompt in cases():
        yield key(model, prompt), lang, task, prompt


def requests(model, gsm8k=None):
    return [
        {
            "custom_id": uid,
            "method": "POST",
            "url": "/v1/chat/completions",
            "body": {
                "model": model,
                "messages": messages(prompt),
                "max_completion_tokens": 16,
                "temperature": 0,
            },
        }
        for uid, _, _, prompt in questions(model, gsm8k)
    ]


def training(count, seed):
    held = {task.identity() for _, task, _ in cases()}
    rows = generate(Curriculum(languages={"en": 1, "hi": 1, "hinglish": 1}, wording="varied"), count, seed)
    for row in rows:
        task = Task(row["tags"][0], *row["operands"])
        if task.identity() in held or partition(row) != "train":
            continue
        if not task.accepts(row["response"]):
            raise ValueError("Unverified training label")
        yield {"messages": [*messages(row["prompt"]), {"role": "assistant", "content": row["response"]}]}


def write(path, records):
    with path.open("x", encoding="utf8") as stream:
        for row in records:
            print(json.dumps(row, ensure_ascii=False, allow_nan=False), file=stream)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(dest, model, count, seed, workers, gsm8k=None):
    if not 100 <= count <= 10000 or not 1 <= workers <= 54 or dest.exists():
        raise ValueError("Use a new directory, 100–10000 candidates and 1–54 workers")
    with TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)
        rows = list(training(count, seed))
        jobs = requests(model, gsm8k)
        files = {"training.jsonl": write(folder / "training.jsonl", rows)}
        for rank in range(workers):
            name = f"requests-{rank:03}.jsonl"
            files[name] = write(folder / name, jobs[rank::workers])
        manifest = {
            "model": model,
            "suite": GSM_SHA256 if gsm8k else "foundry-54",
            "training_rows": len(rows),
            "candidates": count,
            "seed": seed,
            "workers": workers,
            "questions": len(jobs),
            "sha256": files,
        }
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
        folder.rename(dest)
    return manifest


async def dispatch(jobs, concurrency, send):
    # Keep a bounded window full as each completion arrives, without wave barriers.
    queue = iter(jobs)
    results = []

    async def worker():
        for job in queue:
            results.append(await send(job))

    async with asyncio.TaskGroup() as group:
        for _ in range(min(concurrency, len(jobs))):
            group.create_task(worker())
    return results


def validated_response(row, model):
    usage = {}
    response = row.get("response") or {}
    body = response.get("body") or {}
    if row.get("error") or response.get("status_code") != 200:
        raise ValueError("Provider failure; retry the missing requests before scoring")
    if body.get("model") != model:
        raise ValueError("Use the exact model revision for preparation and scoring")
    for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
        value = body["usage"][field]
        if type(value) is not int or value < 0:
            raise ValueError("Invalid usage")
        usage[field] = value
    choice = body["choices"][0]
    value = (choice["message"]["content"] or "").strip()
    return value, usage


def publish(path, records):
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "results"
        write(staged, records)
        os.link(staged, path)


async def execute_shard(jobs, concurrency, send, destination, checkpoint=None):
    completed = {}
    pending = []
    if checkpoint is not None:
        checkpoint.mkdir(mode=0o700, parents=True, exist_ok=True)

    def location(job):
        signature = hashlib.sha256(json.dumps(job, sort_keys=True).encode()).hexdigest()
        return checkpoint / (signature + ".json")

    def checksum(row):
        return hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()

    def accept(job, row):
        if row["custom_id"] != job["custom_id"]:
            raise ValueError("Checkpoint does not match question")
        validated_response(row, job["body"]["model"])
        completed[job["custom_id"]] = row

    for job in jobs:
        if checkpoint is not None and (path := location(job)).exists():
            if path.is_symlink() or path.stat().st_size > 131072:
                raise ValueError("Invalid checkpoint")
            saved = json.loads(path.read_bytes())
            if saved["sha256"] != checksum(saved["row"]):
                raise ValueError("Checkpoint checksum mismatch")
            accept(job, saved["row"])
        else:
            pending.append(job)

    async def record(job):
        row = await send(job)
        accept(job, row)
        if checkpoint is not None:
            publish(location(job), [{"row": row, "sha256": checksum(row)}])

    await dispatch(pending, concurrency, record)
    publish(destination, (completed[job["custom_id"]] for job in jobs))
    return {"completed": len(completed), "resumed": len(jobs) - len(pending)}


async def engine_counters(client, model):
    """Sum vLLM histogram counts and token totals on a dedicated server."""
    async with asyncio.timeout(10), client.stream("GET", "/metrics") as response:
        response.raise_for_status()
        data = bytearray()
        async for chunk in response.aiter_bytes():
            if len(data) + len(chunk) > 2 * 1024 * 1024:
                raise ValueError("Oversized engine metrics")
            data.extend(chunk)
    totals = Counter()
    for line in data.decode().splitlines():
        match = re.fullmatch(r"vllm:iteration_tokens_total_(sum|count)\{([^}]*)\} (\S+)(?: \d+)?", line)
        if match and f'model_name="{model}"' in match[2].split(","):
            value = float(match[3])
            if not value.is_integer() or value < 0:
                raise ValueError("Invalid engine counters")
            totals[match[1]] += int(value)
    if set(totals) != {"sum", "count"}:
        raise ValueError("Missing iteration histogram for this model")
    return totals


def engine_delta(start, end):
    steps = end["count"] - start["count"]
    tokens = end["sum"] - start["sum"]
    if steps < 0 or tokens < 0 or (not steps and tokens):
        raise ValueError("Inconsistent engine counters or server restart")
    return {
        "iterations": steps,
        "scheduled_tokens": tokens,
        "tokens_per_iteration": tokens / steps if steps else None,
    }


async def run(
    model, rank, workers, port, concurrency, destination, gsm8k=None, checkpoint=None, vllm_metrics=False
):
    if (
        not 1 <= workers <= 54
        or not 0 <= rank < workers
        or not 1 <= concurrency <= 32
        or not 1024 <= port <= 65535
    ):
        raise ValueError("Invalid worker topology, port or concurrency")
    if destination.exists():
        raise ValueError("Use a fresh output path")
    # Never load request URLs or messages from untrusted batch files.
    jobs = requests(model, gsm8k)[rank::workers]
    headers = {}
    if token := os.getenv("FOUNDRY_INFERENCE_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}",
        trust_env=False,
        follow_redirects=False,
        headers=headers,
        timeout=90,
    ) as client:
        initial = await engine_counters(client, model) if vllm_metrics else None
        started = time.monotonic()
        latencies = []
        generated = 0

        async def send(job):
            nonlocal generated
            sent = time.monotonic()
            async with asyncio.timeout(120), client.stream("POST", job["url"], json=job["body"]) as response:
                response.raise_for_status()
                raw = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(raw) + len(chunk) > 65536:
                        raise ValueError("Oversized inference response")
                    raw.extend(chunk)
            row = {"custom_id": job["custom_id"], "response": {"status_code": 200, "body": json.loads(raw)}}
            _, usage = validated_response(row, model)
            generated += usage["completion_tokens"]
            latencies.append(time.monotonic() - sent)
            return row

        result = await execute_shard(jobs, concurrency, send, destination, checkpoint)
        elapsed = time.monotonic() - started
        if initial is not None:
            result["engine"] = engine_delta(initial, await engine_counters(client, model))
        return {
            **result,
            "rank": rank,
            "elapsed_s": elapsed,
            "new_completion_tokens": generated,
            "completion_tokens_per_second": generated / elapsed if latencies and elapsed else None,
            "p95_request_s": sorted(latencies)[(95 * len(latencies) - 1) // 100] if latencies else None,
        }


def score(model, paths, gsm8k=None, *, outcomes=None):
    expected = {uid: (lang, task) for uid, lang, task, _ in questions(model, gsm8k)}
    seen = set()
    counters = {}
    usage = Counter()
    for path in paths:
        if path.stat().st_size > 8 * 1024 * 1024:
            raise ValueError("Result file too large")
        with path.open() as stream:
            for line in stream:
                row = json.loads(line)
                uid = row["custom_id"]
                if uid not in expected or uid in seen:
                    raise ValueError("Unknown or duplicate question")
                seen.add(uid)
                lang, task = expected[uid]
                value, tokens = validated_response(row, model)
                usage.update(tokens)
                if outcomes is not None:
                    outcomes[uid] = task.accepts(value)
                valid = (
                    bool(re.fullmatch(r"0|-?[1-9][0-9]{0,11}", value))
                    if gsm8k
                    else bool(re.fullmatch(r"0|[1-9][0-9]{0,11}", value))
                )
                for group in ("overall", lang, task.topic):
                    counts = counters.setdefault(group, Counter(total=0, correct=0, invalid=0))
                    counts["total"] += 1
                    counts["correct"] += int(task.accepts(value))
                    counts["invalid"] += int(not valid)
    if seen != set(expected):
        raise ValueError("Incomplete trial")
    return {
        "model": model,
        "suite": GSM_SHA256 if gsm8k else "foundry-54",
        "scores": counters,
        "usage": usage,
    }


def paired_interval(clusters):
    # Resample entire problems together, keeping translations correlated.
    rng = random.Random(42)
    pairs = [(sum(values), len(values)) for values in clusters.values()]

    def draw():
        sample = rng.choices(pairs, k=len(pairs))
        return 100 * sum(delta for delta, _ in sample) / sum(n for _, n in sample)

    limits = quantiles([draw() for _ in range(2000)], n=40, method="inclusive")
    return [round(limits[i], 4) for i in (0, -1)]


def compare(baseline, candidate, before, after, gsm8k=None):
    if baseline == candidate:
        raise ValueError("Supply distinct model revisions")
    left, right = {}, {}
    first = score(baseline, before, gsm8k, outcomes=left)
    second = score(candidate, after, gsm8k, outcomes=right)
    groups = {}
    changed = []
    clusters = {}
    for uid, lang, task, prompt in questions(baseline, gsm8k):
        old, new = left[uid], right[key(candidate, prompt)]
        cluster = uid if gsm8k else task.identity()
        clusters.setdefault(cluster, []).append(int(new) - int(old))
        if old != new:
            changed.append(
                {
                    "question": key("paired", prompt),
                    "language": lang,
                    "topic": task.topic,
                    "change": "gain" if new else "regression",
                }
            )
        for name in ("overall", lang, task.topic):
            group = groups.setdefault(name, Counter(gains=0, regressions=0, both_correct=0, both_wrong=0))
            if old == new:
                group["both_correct" if old else "both_wrong"] += 1
            else:
                group["gains" if new else "regressions"] += 1
    overall = groups["overall"]
    delta = 100 * (overall["gains"] - overall["regressions"]) / len(left)
    return {
        "baseline": first,
        "candidate": second,
        "delta_percentage_points": round(delta, 4),
        "paired_bootstrap_95_pp": paired_interval(clusters),
        "independent_problem_groups": len(clusters),
        "paired": groups,
        "changed": changed,
    }


def fetch_completed(model, batches, gsm8k=None):
    """Score existing OpenAI Batch outputs. No submission or upload support."""
    if not 1 <= len(batches) <= 54 or any(
        not re.fullmatch(r"batch_[A-Za-z0-9_-]{1,100}", b) for b in batches
    ):
        raise ValueError("Invalid batch IDs")
    token = os.environ.get("OPENAI_API_KEY")
    if not token:
        raise ValueError("Set OPENAI_API_KEY for read-only result retrieval")
    with (
        TemporaryDirectory() as tmp,
        httpx.Client(
            base_url="https://api.openai.com/v1/",
            headers={"Authorization": f"Bearer {token}"},
            trust_env=False,
            follow_redirects=False,
            timeout=60,
        ) as client,
    ):
        paths = []
        for batch in batches:
            response = client.get(f"batches/{batch}")
            response.raise_for_status()
            file_id = completed_file(response.json(), batch)
            path = Path(tmp) / batch
            with client.stream("GET", f"files/{file_id}/content") as result, path.open("xb") as output:
                result.raise_for_status()
                for chunk in result.iter_bytes():
                    if output.tell() + len(chunk) > 8 * 1024 * 1024:
                        raise ValueError("Oversized result")
                    output.write(chunk)
            paths.append(path)
        return score(model, paths, gsm8k)


def completed_file(job, batch):
    file_id = job.get("output_file_id")
    if (
        job.get("id") != batch
        or job.get("endpoint") != "/v1/chat/completions"
        or job.get("status") != "completed"
        or job.get("request_counts", {}).get("failed") != 0
        or not isinstance(file_id, str)
        or not re.fullmatch(r"file-[A-Za-z0-9_-]{1,100}", file_id)
    ):
        raise ValueError("Expected a complete successful chat batch")
    return file_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    plan = modes.add_parser("prepare")
    plan.add_argument("dest", type=Path)
    plan.add_argument("--count", type=int, default=1000)
    plan.add_argument("--seed", type=int, default=42)
    worker = modes.add_parser("worker")
    worker.add_argument("destination", type=Path)
    worker.add_argument("--checkpoint", type=Path)
    worker.add_argument("--vllm-metrics", action="store_true")
    worker.add_argument("--rank", type=int, required=True)
    worker.add_argument("--port", type=int, default=8000)
    worker.add_argument("--concurrency", type=int, default=4)
    report = modes.add_parser("score")
    report.add_argument("paths", nargs="+", type=Path)
    fetch = modes.add_parser("fetch")
    fetch.add_argument("batches", nargs="+")
    for mode in (plan, worker, report, fetch):
        mode.add_argument("--gsm8k", type=Path)
        mode.add_argument("--model", required=True)
    for mode in (plan, worker):
        mode.add_argument("--workers", type=int, default=1)
    paired = modes.add_parser("compare")
    paired.add_argument("--baseline", required=True)
    paired.add_argument("--candidate", required=True)
    paired.add_argument("--before", nargs="+", type=Path, required=True)
    paired.add_argument("--after", nargs="+", type=Path, required=True)
    paired.add_argument("--gsm8k", type=Path)
    args = vars(parser.parse_args())
    mode = args.pop("mode")
    if mode == "worker":
        print(json.dumps(asyncio.run(run(**args))))
    elif mode == "fetch":
        print(json.dumps(fetch_completed(**args)))
    elif mode == "compare":
        print(json.dumps(compare(**args)))
    elif mode == "prepare":
        print(json.dumps(prepare(**args)))
    else:
        print(json.dumps(score(**args)))


if __name__ == "__main__":
    main()
