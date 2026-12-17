"""Run a bounded, operator-reviewed Quassar math experiment without making network calls."""

import argparse
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

from benchmark_answers import cases
from foundry.distillation import Example, publish, reference, select, synthetic
from foundry.identity import normalize, task_key
from foundry.practice import DIMENSIONS, practice_plan, practice_rows
from foundry.verification import Task
from model_trials import write
from student_loop import request, score

PROTOCOL = "quassar-research@1"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def seal(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def read(path):
    with path.open("rb") as stream:
        raw = stream.read(4 * 1024 * 1024 + 1)
    if len(raw) > 4 * 1024 * 1024:
        raise ValueError(f"Input exceeds 4 MiB: {path.name}")
    return raw


def save(path, doc):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf8") as file:
        json.dump(doc, file, sort_keys=True, indent=2, allow_nan=False)
        file.write("\n")


def integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"Expected an integer from {minimum} to {maximum}")
    return value


def sha256(value):
    if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("Expected a lowercase SHA-256")
    return value


def holdout(path, expected):
    raw = read(path)
    if digest(raw) != sha256(expected):
        raise ValueError("Holdout checksum mismatch")
    items = []
    seen = set()
    prompts = set()
    for line in raw.splitlines():
        row = json.loads(line)
        topic, language, level = (row[k] for k in ("topic", "language", "difficulty"))
        if any(
            label not in allowed for label, allowed in zip((topic, language, level), DIMENSIONS, strict=True)
        ):
            raise ValueError("Unsupported holdout slice")
        operands = row["operands"]
        if len(operands) != (3 if topic == "algebra" else 2):
            raise ValueError("Invalid holdout operands")
        task = Task(topic, *(integer(n, 0, 1_000_000) for n in operands))
        reference(task)
        prompt = row["prompt"]
        key = task_key(task)
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 1000:
            raise ValueError("Invalid holdout prompt")
        normalized = normalize(prompt)
        if key in seen or normalized in prompts:
            raise ValueError("Duplicate holdout problem or prompt")
        seen.add(key)
        prompts.add(normalized)
        items.append(Example(task, prompt, language, level, 0, key, key, "test"))
    integer(len(items), 1, 2000)
    return items


def literal(item):
    return item.prompt


def workspace(config_path, round_number, history):
    raw = read(config_path)
    cfg = json.loads(raw)
    if cfg["protocol"] != PROTOCOL or not isinstance(cfg["rounds"], list):
        raise ValueError("Wrong research protocol")
    integer(len(cfg["rounds"]), 1, 8)
    integer(round_number, 1, len(cfg["rounds"]))
    if len(history) != round_number - 1:
        raise ValueError("Provide one approved earlier result per completed round, in order")
    budget = cfg["budget"]
    integer(budget["rows"], 1, 8000)
    integer(budget["rows_per_round"], 1, 1000)
    integer(budget["evaluation_tokens"], 1, 100_000_000)
    cfg_hash = digest(raw)
    known = {task_key(task) for _, task, _ in cases()}
    frozen = []
    for index, spec in enumerate(cfg["rounds"]):
        for label in ("baseline", "candidate"):
            model = spec[label]
            if not isinstance(model["id"], str) or not model["id"].strip():
                raise ValueError("Missing exact served model ID")
            if model.get("weights_sha256") is not None or (index == 0 and label == "baseline"):
                sha256(model.get("weights_sha256"))
        if spec["baseline"]["id"] == spec["candidate"]["id"]:
            raise ValueError("Baseline and candidate must be distinct revisions")
        if index and spec["baseline"]["id"] != cfg["rounds"][index - 1]["candidate"]["id"]:
            raise ValueError("Next baseline must use the previous candidate's served ID")
        items = holdout(config_path.parent / spec["holdout"], spec["holdout_sha256"])
        keys = {item.key for item in items}
        if keys & known:
            raise ValueError("Holdouts overlap each other or the built-in benchmark")
        frozen.append(items)
        known |= keys
    base, _ = select(
        synthetic(cfg["base"]["count"], cfg["base"]["seed"]),
        {task.identity() for items in frozen for task in (item.task for item in items)}
        | {task.identity() for _, task, _ in cases()},
    )
    diagnosis = [item for item in base if item.split == "validation"]
    if not diagnosis:
        raise ValueError("The base source has no diagnostic validation examples")
    known |= {item.key for item in base}
    spent_rows = spent_tokens = 0
    previous = None
    promoted = None
    for index, (report_path, expected) in enumerate(history, 1):
        result = json.loads(read(report_path))
        prior = cfg["rounds"][index - 1]["candidate"]
        promoted = result["candidate"]["model"]
        weights = sha256(promoted["weights_sha256"])
        if (
            seal(result) != sha256(expected)
            or result["config_sha256"] != cfg_hash
            or result["round"] != index
            or result["previous_result_sha256"] != previous
            or result["decision"] != "review_for_next_round"
            or promoted["id"] != prior["id"]
            or prior.get("weights_sha256", weights) != weights
            or cfg["rounds"][index]["baseline"].get("weights_sha256", weights) != weights
        ):
            raise ValueError("History requires a matching human-approved result and promoted model")
        generated = result["generated_keys"]
        keys = {sha256(key) for key in generated}
        if not keys or keys & known or len(keys) != len(generated):
            raise ValueError("Overlapping or invalid history training identities")
        known |= keys
        spent_rows += integer(len(keys), 1, budget["rows_per_round"])
        spent_tokens += integer(result["evaluation_tokens"], 1, budget["evaluation_tokens"])
        previous = expected
    if spent_rows >= budget["rows"] or spent_tokens >= budget["evaluation_tokens"]:
        raise ValueError("Campaign budget exhausted")
    return (
        cfg,
        cfg_hash,
        cfg["rounds"][round_number - 1],
        diagnosis,
        frozen[round_number - 1],
        known,
        (
            spent_rows,
            spent_tokens,
            previous,
        ),
    )


def proposal(context, diagnosis_path, round_number):
    cfg, cfg_hash, spec, diagnosis, _, _, (rows, tokens, previous) = context
    report = score(diagnosis, spec["baseline"]["id"], [diagnosis_path])
    used = report["usage"]["total_tokens"]
    if used > cfg["budget"]["evaluation_tokens"] - tokens:
        raise ValueError("Imported diagnosis exceeds the remaining evaluation token budget")
    limit = min(cfg["budget"]["rows_per_round"], cfg["budget"]["rows"] - rows)
    if used == cfg["budget"]["evaluation_tokens"] - tokens:
        limit = 0
    plan = practice_plan(report["slices"], report["correct"], report["total"], limit)
    return {
        "protocol": PROTOCOL,
        "config_sha256": cfg_hash,
        "round": round_number,
        "previous_result_sha256": previous,
        "baseline": spec["baseline"],
        "candidate": spec["candidate"],
        "diagnosis": report,
        "seed": cfg["base"]["seed"] ^ round_number,
        "rows_remaining_after": cfg["budget"]["rows"] - rows - plan["suggested_sample_count"],
        "evaluation_tokens_remaining_before_comparison": cfg["budget"]["evaluation_tokens"] - tokens - used,
        "quotas": plan["practice_counts"],
    }


def generate_pack(context, plan, approval, destination):
    if seal(plan) != sha256(approval):
        raise ValueError("Approval must match the current plan SHA-256")
    if not plan["quotas"]:
        raise ValueError("Stopped: no diagnostic errors or no remaining budget")
    rows = practice_rows(plan["quotas"], plan["seed"], context[5])
    examples, dropped = select(((row, Task(row["tags"][0], *row["operands"]), None) for row in rows), set())
    keys = {item.key for item in examples}
    observed = Counter("/".join((item.task.topic, item.language, item.difficulty)) for item in examples)
    if (
        dropped
        or keys & context[5]
        or any(item.split != "train" for item in examples)
        or observed != plan["quotas"]
    ):
        raise ValueError("Generated pack violates approved quotas or exclusions")
    return publish(
        destination,
        examples,
        {"research_plan_sha256": approval, "practice_counts": plan["quotas"]},
        minimum=100,
    )


def compare(context, plan, pack, baseline_path, candidate_path, candidate_weights=None):
    cfg, _, spec, _, test, excluded, (_, _, previous) = context
    pinned = spec["candidate"].get("weights_sha256")
    weights = sha256(candidate_weights or pinned)
    if (pinned and weights != pinned) or weights == spec["baseline"]["weights_sha256"]:
        raise ValueError("Candidate weights must match their attestation and differ from baseline")
    candidate_model = {"id": spec["candidate"]["id"], "weights_sha256": weights}
    manifest = json.loads(read(pack / "manifest.json"))
    if manifest["research_plan_sha256"] != seal(plan):
        raise ValueError("Training pack does not match this round")
    for filename in ("train.jsonl", "audit.jsonl"):
        if digest(read(pack / filename)) != manifest["files"][filename]["sha256"]:
            raise ValueError("Training pack checksum mismatch")
    audit = [json.loads(line) for line in read(pack / "audit.jsonl").splitlines()]
    keys = {sha256(row["problem"]) for row in audit}
    if keys & excluded or len(keys) != len(audit) or len(keys) != sum(plan["quotas"].values()):
        raise ValueError("Training pack violates the research split")
    first = score(test, spec["baseline"]["id"], [baseline_path], prompt=literal, paired=True)
    second = score(test, spec["candidate"]["id"], [candidate_path], prompt=literal, paired=True)
    used = first["usage"]["total_tokens"] + second["usage"]["total_tokens"]
    remaining = plan["evaluation_tokens_remaining_before_comparison"]
    if used > remaining:
        raise ValueError("Imported comparison exceeds the remaining evaluation token budget")
    before, after = first.pop("outcomes"), second.pop("outcomes")
    gained = sum(not before[k] and after[k] for k in before)
    lost = sum(before[k] and not after[k] for k in before)
    second_by_slice = {s["name"]: s["correct"] for s in second["slices"]}
    regressions = [s["name"] for s in first["slices"] if second_by_slice[s["name"]] < s["correct"]]
    can_continue = (
        gained > lost
        and not regressions
        and used < remaining
        and plan["rows_remaining_after"] > 0
        and plan["round"] < len(cfg["rounds"])
    )
    return {
        "protocol": PROTOCOL,
        "config_sha256": plan["config_sha256"],
        "previous_result_sha256": previous,
        "round": plan["round"],
        "plan_sha256": seal(plan),
        "dataset_sha256": manifest["files"]["train.jsonl"]["sha256"],
        "generated_keys": sorted(keys),
        "holdout_sha256": spec["holdout_sha256"],
        "baseline": {"model": spec["baseline"], **first},
        "candidate": {"model": candidate_model, **second},
        "paired": {"improved": gained, "regressed": lost},
        "regressed_slices": regressions,
        "evaluation_tokens": plan["diagnosis"]["usage"]["total_tokens"] + used,
        "decision": "review_for_next_round" if can_continue else "stop_for_review",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "plan", "generate", "compare"))
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--round", type=int, default=1)
    parser.add_argument(
        "--prior", nargs=2, action="append", default=[], metavar=("RESULT", "APPROVED_SHA256")
    )
    parser.add_argument("--diagnosis", type=Path)
    parser.add_argument("--approve")
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--candidate-weights")
    args = parser.parse_args()
    context = workspace(args.config, args.round, [(Path(path), sha) for path, sha in args.prior])
    _, _, spec, diagnosis, test, _, _ = context
    if args.action == "prepare":
        args.output.mkdir(mode=0o700)
        for name, items, model, prompt in (
            ("diagnosis", diagnosis, spec["baseline"]["id"], None),
            ("baseline", test, spec["baseline"]["id"], literal),
            ("candidate", test, spec["candidate"]["id"], literal),
        ):
            write(
                args.output / f"{name}.jsonl",
                [request(item, model, prompt) if prompt else request(item, model) for item in items],
            )
        return
    if not args.diagnosis:
        parser.error("This action requires --diagnosis")
    plan = proposal(context, args.diagnosis, args.round)
    if args.action == "generate":
        if not args.approve:
            parser.error("Generation requires the reviewed plan hash from --approve")
        print(json.dumps(generate_pack(context, plan, args.approve, args.output)["files"]))
        return
    if args.action == "compare" and not all((args.pack, args.baseline, args.candidate)):
        parser.error("Comparison requires --pack, --baseline and --candidate")
    result = (
        compare(context, plan, args.pack, args.baseline, args.candidate, args.candidate_weights)
        if args.action == "compare"
        else plan
    )
    save(args.output, result)
    print(seal(result))


if __name__ == "__main__":
    main()
