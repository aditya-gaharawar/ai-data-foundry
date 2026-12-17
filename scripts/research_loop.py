"""Run a bounded, operator-reviewed Quassar math experiment without making network calls."""

import argparse
import hashlib
import json
import os
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark_answers import cases
from foundry.distillation import Example, publish, reference, select, synthetic
from foundry.identity import normalize, task_key
from foundry.practice import BALANCED, DIMENSIONS, PREFIX, practice_plan, practice_rows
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


def training_parameters(value):
    if set(value) != {"seed", "steps", "tokens", "recipe_sha256", "common_data_sha256"}:
        raise ValueError("Training contract requires seed, steps, tokens, recipe and common data digests")
    integer(value["seed"], 0, 2**31 - 1)
    integer(value["steps"], 1, 10_000_000)
    integer(value["tokens"], value["steps"], 10**12)
    sha256(value["recipe_sha256"])
    sha256(value["common_data_sha256"])
    return value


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
    controlled = "matched_training" in cfg
    if controlled:
        training_parameters(cfg["matched_training"])
    min_holdout = integer(cfg.get("minimum_holdout", 20 if controlled else 1), 1, 2000)
    cfg_hash = digest(raw)
    known = {task_key(task) for _, task, _ in cases()}
    frozen = []
    for index, spec in enumerate(cfg["rounds"]):
        if controlled != ("control" in spec):
            raise ValueError("Every matched campaign round requires a balanced control model")
        labels = ("baseline", "candidate", "control") if controlled else ("baseline", "candidate")
        for label in labels:
            model = spec[label]
            if not isinstance(model["id"], str) or not model["id"].strip():
                raise ValueError("Missing exact served model ID")
            if model.get("weights_sha256") is not None or (index == 0 and label == "baseline"):
                sha256(model.get("weights_sha256"))
        if len({spec[label]["id"] for label in labels}) != len(labels):
            raise ValueError("Baseline and candidate must be distinct revisions")
        if index and spec["baseline"]["id"] != cfg["rounds"][index - 1]["candidate"]["id"]:
            raise ValueError("Next baseline must use the previous candidate's served ID")
        items = holdout(config_path.parent / spec["holdout"], spec["holdout_sha256"])
        if len(items) < min_holdout:
            raise ValueError("Frozen holdout is smaller than the campaign minimum")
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
        if controlled:
            control = result["control"]["generated_keys"]
            if len(control) != len(generated):
                raise ValueError("Unequal historical training allocations")
            generated = generated + control
        keys = {sha256(key) for key in generated}
        if not keys or keys & known or len(keys) != len(generated):
            raise ValueError("Overlapping or invalid history training identities")
        known |= keys
        spent_rows += integer(len(keys), 1, budget["rows_per_round"])
        spent_tokens += integer(result["evaluation_tokens"], 1, budget["evaluation_tokens"])
        previous = expected
    if spent_rows >= budget["rows"] or spent_tokens >= budget["evaluation_tokens"]:
        raise ValueError("Campaign budget exhausted")
    active = cfg["rounds"][round_number - 1]
    if promoted:
        active = {**active, "baseline": promoted}
    return (
        cfg,
        cfg_hash,
        active,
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
    matched = "matched_training" in cfg
    arms = 2 if matched else 1
    limit //= arms
    plan = practice_plan(report["slices"], report["correct"], report["total"], limit)
    control = {}
    if matched:
        groups = [
            {**entry, "name": BALANCED + entry["name"].removeprefix(PREFIX)} for entry in report["slices"]
        ]
        balanced = practice_plan(groups, report["correct"], report["total"], limit)
        control = {
            "control": spec["control"],
            "balanced_quotas": balanced["practice_counts"],
            "matched_training": cfg["matched_training"],
        }
    return {
        **control,
        "protocol": PROTOCOL,
        "config_sha256": cfg_hash,
        "round": round_number,
        "previous_result_sha256": previous,
        "baseline": spec["baseline"],
        "candidate": spec["candidate"],
        "diagnosis": report,
        "seed": cfg["base"]["seed"] ^ round_number,
        "rows_remaining_after": cfg["budget"]["rows"] - rows - arms * plan["suggested_sample_count"],
        "evaluation_tokens_remaining_before_comparison": cfg["budget"]["evaluation_tokens"] - tokens - used,
        "quotas": plan["practice_counts"],
    }


def training_examples(quotas, seed, excluded):
    rows = practice_rows(quotas, seed, excluded)
    examples, dropped = select(((row, Task(row["tags"][0], *row["operands"]), None) for row in rows), set())
    keys = {item.key for item in examples}
    observed = Counter("/".join((item.task.topic, item.language, item.difficulty)) for item in examples)
    if dropped or keys & excluded or any(item.split != "train" for item in examples) or observed != quotas:
        raise ValueError("Generated pack violates approved quotas or exclusions")
    return examples


def generate_pack(context, plan, approval, destination):
    if seal(plan) != sha256(approval):
        raise ValueError("Approval must match the current plan SHA-256")
    if not plan["quotas"]:
        raise ValueError("Stopped: no diagnostic errors or no remaining budget")
    examples = training_examples(plan["quotas"], plan["seed"], context[5])
    metadata = {"research_plan_sha256": approval, "practice_counts": plan["quotas"]}
    if "control" not in plan:
        return publish(destination, examples, metadata, minimum=100)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    control = training_examples(
        plan["balanced_quotas"], plan["seed"], context[5] | {item.key for item in examples}
    )
    if len(examples) != len(control):
        raise ValueError("Matched arms must generate the same number of training identities")
    with TemporaryDirectory(dir=destination.parent) as tmp:
        folder = Path(tmp)
        targeted = publish(folder / "targeted", examples, {**metadata, "arm": "targeted"}, minimum=100)
        balanced = publish(
            folder / "balanced",
            control,
            {**metadata, "arm": "balanced", "practice_counts": plan["balanced_quotas"]},
            minimum=100,
        )
        save(
            folder / "training-contract.json",
            {
                "research_plan_sha256": approval,
                "base_weights_sha256": plan["baseline"]["weights_sha256"],
                "training": plan["matched_training"],
                "arms": {
                    label: {
                        "dataset": f"{label}/train.jsonl",
                        "practice_sha256": manifest["files"]["train.jsonl"]["sha256"],
                        "served_id": plan[model]["id"],
                    }
                    for label, manifest, model in (
                        ("targeted", targeted, "candidate"),
                        ("balanced", balanced, "control"),
                    )
                },
            },
        )
        folder.rename(destination)
    return {"targeted": targeted, "balanced": balanced}


def pack_evidence(pack, plan, excluded, quotas, arm=None):
    manifest = json.loads(read(pack / "manifest.json"))
    if manifest["research_plan_sha256"] != seal(plan) or manifest.get("arm") != arm:
        raise ValueError("Training pack does not match this round and arm")
    for filename in ("train.jsonl", "audit.jsonl"):
        if digest(read(pack / filename)) != manifest["files"][filename]["sha256"]:
            raise ValueError("Training pack checksum mismatch")
    audit = [json.loads(line) for line in read(pack / "audit.jsonl").splitlines()]
    keys = {sha256(row["problem"]) for row in audit}
    observed = Counter("/".join(row[k] for k in ("topic", "language", "difficulty")) for row in audit)
    if (
        keys & excluded
        or len(keys) != len(audit)
        or observed != quotas
        or any(row["split"] != "train" or row["source"] != "verified.text@1" for row in audit)
    ):
        raise ValueError("Training pack violates the research split or approved quotas")
    return manifest["files"]["train.jsonl"]["sha256"], keys


def model_attestation(config, supplied, baseline_weights):
    pinned = config.get("weights_sha256")
    weights = sha256(supplied or pinned)
    if (pinned and weights != pinned) or weights == baseline_weights:
        raise ValueError("Candidate/control weights must match their attestation and differ from baseline")
    return {"id": config["id"], "weights_sha256": weights}


def verified_receipts(path, contract, baseline, candidate, control, target_sha, control_sha):
    if path is None:
        raise ValueError("Matched comparison requires both training receipts")
    receipts = json.loads(read(path))
    if set(receipts) != {"targeted", "balanced"}:
        raise ValueError("Expected targeted and balanced receipts")
    for arm, model, dataset in (("targeted", candidate, target_sha), ("balanced", control, control_sha)):
        receipt = receipts[arm]
        actual = training_parameters({key: receipt[key] for key in contract})
        if (
            actual != contract
            or receipt["base_weights_sha256"] != baseline["weights_sha256"]
            or receipt["model_weights_sha256"] != model["weights_sha256"]
            or receipt["practice_sha256"] != dataset
        ):
            raise ValueError(f"{arm} receipt does not match the approved training contract")
    return seal(receipts)


def paired_difference(reference, candidate):
    before, after = reference["outcomes"], candidate["outcomes"]
    return {
        "improved": sum(not before[k] and after[k] for k in before),
        "regressed": sum(before[k] and not after[k] for k in before),
    }


def slice_regressions(reference, candidate):
    after = {row["name"]: row["correct"] for row in candidate["slices"]}
    return [row["name"] for row in reference["slices"] if after[row["name"]] < row["correct"]]


def summary(model, result):
    return {"model": model, **{key: value for key, value in result.items() if key != "outcomes"}}


def compare(
    context,
    plan,
    pack,
    baseline_path,
    candidate_path,
    candidate_weights=None,
    *,
    control_path=None,
    control_weights=None,
    training_receipts=None,
):
    cfg, _, spec, _, test, excluded, (_, _, previous) = context
    baseline = spec["baseline"]
    candidate = model_attestation(spec["candidate"], candidate_weights, baseline["weights_sha256"])
    matched = "control" in plan
    target_sha, keys = pack_evidence(
        pack / "targeted" if matched else pack,
        plan,
        excluded,
        plan["quotas"],
        "targeted" if matched else None,
    )
    first = score(test, baseline["id"], [baseline_path], prompt=literal, paired=True)
    second = score(test, candidate["id"], [candidate_path], prompt=literal, paired=True)
    used = first["usage"]["total_tokens"] + second["usage"]["total_tokens"]
    delta = paired_difference(first, second)
    regressions = slice_regressions(first, second)
    beats_control = True
    comparison = {}
    if matched:
        if control_path is None:
            raise ValueError("Matched comparison requires balanced control responses")
        control = model_attestation(spec["control"], control_weights, baseline["weights_sha256"])
        if control["weights_sha256"] == candidate["weights_sha256"]:
            raise ValueError("Targeted and balanced models must use distinct weights")
        control_sha, control_keys = pack_evidence(
            pack / "balanced", plan, excluded | keys, plan["balanced_quotas"], "balanced"
        )
        if len(keys) != len(control_keys):
            raise ValueError("Matched comparison requires equal training identities per arm")
        receipts_sha = verified_receipts(
            training_receipts, plan["matched_training"], baseline, candidate, control, target_sha, control_sha
        )
        third = score(test, control["id"], [control_path], prompt=literal, paired=True)
        used += third["usage"]["total_tokens"]
        control_delta = paired_difference(third, second)
        control_regressions = slice_regressions(third, second)
        beats_control = control_delta["improved"] > control_delta["regressed"] and not control_regressions
        comparison = {
            "control": {
                **summary(control, third),
                "dataset_sha256": control_sha,
                "generated_keys": sorted(control_keys),
            },
            "targeted_vs_balanced": control_delta,
            "targeted_vs_balanced_regressed_slices": control_regressions,
            "training_receipts_sha256": receipts_sha,
        }
    elif any((control_path, control_weights, training_receipts)):
        raise ValueError("Configure matched_training before supplying control evidence")
    remaining = plan["evaluation_tokens_remaining_before_comparison"]
    if used > remaining:
        raise ValueError("Imported comparison exceeds the remaining evaluation token budget")
    can_continue = (
        delta["improved"] > delta["regressed"]
        and not regressions
        and beats_control
        and used < remaining
        and plan["rows_remaining_after"] > 0
        and plan["round"] < len(cfg["rounds"])
    )
    return {
        **comparison,
        "protocol": PROTOCOL,
        "config_sha256": plan["config_sha256"],
        "previous_result_sha256": previous,
        "round": plan["round"],
        "plan_sha256": seal(plan),
        "dataset_sha256": target_sha,
        "generated_keys": sorted(keys),
        "holdout_sha256": spec["holdout_sha256"],
        "baseline": summary(baseline, first),
        "candidate": summary(candidate, second),
        "paired": delta,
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
    parser.add_argument("--control", type=Path)
    parser.add_argument("--control-weights")
    parser.add_argument("--training-receipts", type=Path)
    args = parser.parse_args()
    context = workspace(args.config, args.round, [(Path(path), sha) for path, sha in args.prior])
    _, _, spec, diagnosis, test, _, _ = context
    if args.action == "prepare":
        args.output.mkdir(mode=0o700)
        jobs = [
            ("diagnosis", diagnosis, spec["baseline"]["id"], None),
            ("baseline", test, spec["baseline"]["id"], literal),
            ("candidate", test, spec["candidate"]["id"], literal),
        ]
        if "control" in spec:
            jobs.append(("control", test, spec["control"]["id"], literal))
        for name, items, model, prompt in jobs:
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
        output = generate_pack(context, plan, args.approve, args.output)
        print(
            json.dumps(
                {arm: manifest["files"] for arm, manifest in output.items()}
                if "control" in plan
                else output["files"]
            )
        )
        return
    if args.action == "compare" and not all((args.pack, args.baseline, args.candidate)):
        parser.error("Comparison requires --pack, --baseline and --candidate")
    result = (
        compare(
            context,
            plan,
            args.pack,
            args.baseline,
            args.candidate,
            args.candidate_weights,
            control_path=args.control,
            control_weights=args.control_weights,
            training_receipts=args.training_receipts,
        )
        if args.action == "compare"
        else plan
    )
    save(args.output, result)
    print(seal(result))


if __name__ == "__main__":
    main()
