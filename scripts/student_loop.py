"""Prepare validation prompts, score completed responses or generate balanced training practice."""

import argparse
import hashlib
import json
from collections import Counter
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark_answers import cases
from benchmark_generation import paraphrase
from foundry.distillation import SYSTEM, certificate, exported, publish, select, synthetic
from foundry.practice import DIMENSIONS, PREFIX, practice_rows
from foundry.verification import Task
from model_trials import validated_response, write


def validation(rows):
    examples, _ = select(rows, {t.identity() for _, t, _ in cases()})
    held = [item for item in examples if item.split == "validation"]
    if not held:
        raise ValueError("Source has no validation rows")
    return held


def question(item):
    task = item.task
    operands = [task.a, task.b]
    if task.topic == "algebra":
        operands.append(task.constant)
    return paraphrase({"tags": [task.topic, item.language, item.difficulty], "operands": operands})["prompt"]


def request(item, model, prompt=question):
    body = {
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt(item)}],
        "max_tokens": 96,
        "temperature": 0,
    }
    key = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    return {"method": "POST", "url": "/v1/chat/completions", "custom_id": key, "body": body}


def counts(outcomes):
    groups = {}
    for item, ok in outcomes:
        key = PREFIX + "/".join((item.task.topic, item.language, item.difficulty))
        group = groups.setdefault(key, {"name": key, "correct": 0, "total": 0})
        group["total"] += 1
        group["correct"] += int(ok)
    return [groups[k] for k in sorted(groups)]


def score(items, model, paths, *, prompt=question, paired=False):
    pending = {request(item, model, prompt)["custom_id"]: item for item in items}
    if len(pending) != len(items):
        raise ValueError("Repeated validation prompt")
    outcomes = []
    usage = Counter()
    for path in paths:
        with path.open("rb") as stream:
            while line := stream.readline(65537):
                if len(line) > 65536:
                    raise ValueError("Oversized result")
                row = json.loads(line)
                item = pending.pop(row["custom_id"], None)
                if item is None:
                    raise ValueError("Unexpected or duplicate validation response")
                value, tokens = validated_response(row, model)
                if (
                    tokens["prompt_tokens"] + tokens["completion_tokens"] != tokens["total_tokens"]
                    or tokens["completion_tokens"] > 96
                ):
                    raise ValueError("Inconsistent validation usage")
                usage.update(tokens)
                choices = row["response"]["body"]["choices"]
                if len(choices) != 1 or choices[0]["message"].get("role") != "assistant":
                    raise ValueError("Expected one assistant response")
                choice = choices[0]
                message = choice["message"]
                ok = (
                    choice.get("finish_reason") == "stop"
                    and not message.get("refusal")
                    and not message.get("tool_calls")
                    and certificate(item.task, value) is not None
                )
                outcomes.append((item, ok))
    if pending:
        raise ValueError("Incomplete validation run")
    return {
        "correct": sum(ok for _, ok in outcomes),
        "total": len(outcomes),
        "slices": counts(outcomes),
        "usage": usage,
        **({"outcomes": {item.key: ok for item, ok in outcomes}} if paired else {}),
    }


def supplement(rows, destination, per_group, seed, source):
    if not 1 <= per_group <= 13 or not 0 <= seed < 2**31:
        raise ValueError("Use 1 to 13 tasks per group and a 31-bit nonnegative seed")
    held = {task.identity() for _, task, _ in cases()}
    original, _ = select(rows, held)
    excluded = {item.key for item in original}
    quotas = {"/".join(cell): per_group for cell in product(*DIMENSIONS)}
    extra = practice_rows(quotas, seed, excluded)
    examples, dropped = select(((row, Task(row["tags"][0], *row["operands"]), None) for row in extra), held)
    if dropped or any(item.split != "train" or item.key in excluded for item in examples):
        raise ValueError("Practice overlaps an existing or reserved problem")
    return publish(
        destination,
        examples,
        {
            "parallel_languages": True,
            "practice": "balanced@1",
            "seed": seed,
            "practice_counts": quotas,
            "excluded_source": source,
            "excluded_keys_sha256": hashlib.sha256("".join(sorted(excluded)).encode()).hexdigest(),
        },
        minimum=100,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "score", "supplement"))
    parser.add_argument("destination", type=Path)
    parser.add_argument("--model")
    parser.add_argument("--per-group", type=int)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--count", type=int, default=10000)
    parser.add_argument("--responses", type=Path, nargs="+")
    args = parser.parse_args()
    if args.destination.exists() or args.destination.is_symlink() or bool(args.source) != bool(args.sha256):
        parser.error("Use a fresh directory and supply both --source and --sha256 for an export")
    if (args.action == "score") != bool(args.responses):
        parser.error("Only score requires completed --responses")
    rows = exported(args.source, args.sha256) if args.source else synthetic(args.count, args.seed)
    source = {"sha256": args.sha256} if args.source else {"seed": args.seed, "count": args.count}
    if args.action == "supplement":
        if args.model or args.per_group is None:
            parser.error("Supplement requires --per-group and takes no model")
        result = supplement(rows, args.destination, args.per_group, args.seed, source)
        print(json.dumps(result["files"]))
        return
    if not args.model or args.per_group is not None:
        parser.error("Prepare and score require --model and take no --per-group")
    items = validation(rows)
    report = {
        "model": args.model,
        "protocol": "student-validation@1",
        "questions": len(items),
        "source": source,
    }
    jobs = [request(item, args.model) for item in items]
    report["request_ids_sha256"] = hashlib.sha256("".join(j["custom_id"] for j in jobs).encode()).hexdigest()
    with TemporaryDirectory(dir=args.destination.parent) as tmp:
        output = Path(tmp)
        if args.action == "prepare":
            report["file_sha256"] = write(output / "requests.jsonl", jobs)
        else:
            report.update(score(items, args.model, args.responses))
            lines = [
                f"{r['name'].removeprefix(PREFIX)} {r['correct']} {r['total']}" for r in report["slices"]
            ]
            (output / "groups.txt").write_text("\n".join(lines) + "\n")
        (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        output.rename(args.destination)
    print(json.dumps({k: v for k, v in report.items() if k != "slices"}))


if __name__ == "__main__":
    main()
