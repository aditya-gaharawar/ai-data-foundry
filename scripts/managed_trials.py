"""Operator-only Together trials. Preparing an approval digest is entirely offline."""

import argparse
import hashlib
import json
import os
import re
from decimal import ROUND_CEILING, Decimal
from pathlib import Path

import httpx
from model_trials import publish, requests, score, validated_response

ORIGIN = "https://api.together.ai"
TUNES = "/v1/fine-tunes"


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", value):
        raise ValueError("Invalid provider ID")
    return value


def charge(prompt, completion, rates):
    # Rates in USD/million tokens equal microdollars per token.
    return int((prompt * rates[0] + completion * rates[1]).to_integral_value(rounding=ROUND_CEILING))


def plan(model, budget, file_id=None, rates=None):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,199}", model) or not 0 < budget <= 10**12:
        raise ValueError("Invalid model or budget in microdollars")
    spec = {"origin": ORIGIN, "model": model, "budget_microusd": budget}
    if file_id is not None:
        spec["training"] = {
            "model": model,
            "training_file": identifier(file_id),
            "n_epochs": 1,
            "n_evals": 0,
            "training_type": {
                "type": "Lora",
                "lora_r": 8,
                "lora_alpha": 16,
                "lora_dropout": 0.0,
                "lora_trainable_modules": "all-linear",
            },
            "training_method": {"method": "sft", "train_on_inputs": False},
        }
        spec["optimizer"] = {
            "learning_rate": 0.00001,
            "warmup_ratio": 0.0,
            "max_grad_norm": 1.0,
            "weight_decay": 0.0,
            "random_seed": 42,
            "n_checkpoints": 1,
        }
    else:
        if (
            not rates
            or len(rates) != 2
            or not all(rate.is_finite() and Decimal("0.000001") <= rate <= 100000 for rate in rates)
        ):
            raise ValueError("Supply positive input and output USD per million tokens")
        jobs = requests(model)
        for job in jobs:
            body = job["body"]
            body["max_tokens"] = body.pop("max_completion_tokens")
        spec["rates"] = [str(rate) for rate in rates]
        spec["jobs"] = jobs
        # Allow one token per input byte and headroom for the model's chat template.
        spec["reserves"] = [
            charge(sum(len(m["content"].encode()) for m in j["body"]["messages"]) + 256, 16, rates)
            for j in jobs
        ]
        if sum(spec["reserves"]) > budget:
            raise ValueError("Estimated inference exceeds budget")
    return spec


def digest(spec):
    return hashlib.sha256(json.dumps(spec, sort_keys=True, allow_nan=False).encode()).hexdigest()


def call(client, path, payload=None):
    with client.stream("POST" if payload else "GET", path, json=payload) as response:
        response.raise_for_status()
        raw = bytearray()
        for block in response.iter_bytes():
            if len(raw) + len(block) > 256 * 1024:
                raise ValueError("Oversized provider response")
            raw.extend(block)
    return json.loads(raw)


def receipt(directory, name, data):
    with (directory / name).open("x") as stream:
        json.dump(data, stream, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def submit(client, spec, approval, ledger):
    if approval != digest(spec):
        raise ValueError("Approval does not match this plan")
    folder = ledger / approval
    budget = spec["budget_microusd"]
    if training := spec.get("training"):
        quote = call(client, TUNES + "/estimate-price", training)
        if quote.get("estimation_available") is not True or quote.get("allowed_to_proceed") is not True:
            raise ValueError("Training estimate unavailable or denied")
        price = Decimal(str(quote["estimated_total_price"]))
        if not price.is_finite() or not 0 < price <= Decimal(budget) / 1000000:
            raise ValueError("Training quote outside approved budget")
        reserve = int((price * 1000000).to_integral_value(rounding=ROUND_CEILING))
    else:
        reserve = sum(spec["reserves"])
    # Never replay an ambiguous POST. Keep this directory even on timeout or process failure.
    folder.mkdir(mode=0o700)
    receipt(ledger, approval + ".json", {"plan": spec, "reserved_microusd": reserve})
    if training:
        job = call(client, TUNES, {**training, **spec["optimizer"]})
        result = {"id": identifier(job["id"]), "reserved_microusd": reserve}
        receipt(folder, "job.json", result)
        return result
    rates = list(map(Decimal, spec["rates"]))
    rows = []
    used = 0
    for job, estimate in zip(spec["jobs"], spec["reserves"], strict=True):
        body = call(client, job["url"], job["body"])
        row = {"custom_id": job["custom_id"], "response": {"status_code": 200, "body": body}}
        _, usage = validated_response(row, spec["model"])
        prompt, completion = usage["prompt_tokens"], usage["completion_tokens"]
        cost = charge(prompt, completion, rates)
        receipt(folder, job["custom_id"] + ".json", {"row": row, "microusd": cost})
        used += cost
        if prompt + completion != usage["total_tokens"] or completion > 16 or cost > estimate:
            raise ValueError("Unexpected usage, reconcile provider account before continuing")
        rows.append(row)
    output = folder / "results.jsonl"
    publish(output, rows)
    result = {**score(spec["model"], [output]), "usage_microusd": used, "reserved_microusd": reserve}
    receipt(folder, "usage.json", result)
    return result


def status(client, folder):
    job = json.loads((folder / "job.json").read_text())
    data = call(client, TUNES + "/" + identifier(job["id"]))
    if data["id"] != job["id"]:
        raise ValueError("Unexpected job ID")
    return {
        **job,
        "status": data["status"],
        "model": data.get("model_output_name"),
        "provider_total_price": data.get("total_price"),
    }


def reconcile(folder, job_id, billed):
    job = json.loads((folder / "job.json").read_text())
    if job["id"] != identifier(job_id) or billed < 0:
        raise ValueError("Check billed amount and job ID against the final invoice")
    result = {**job, "invoice_microusd": billed, "variance_microusd": billed - job["reserved_microusd"]}
    receipt(folder, "invoice.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    for name in ("infer", "train"):
        sub = modes.add_parser(name)
        sub.add_argument("--model", required=True)
        sub.add_argument("--budget-microusd", type=int, required=True)
        sub.add_argument("--approve")
        sub.add_argument("--ledger", type=Path)
        if name == "train":
            sub.add_argument("--file-id", required=True)
        else:
            sub.add_argument("--rates", nargs=2, type=Decimal, required=True)
    modes.add_parser("status").add_argument("folder", type=Path)
    invoice = modes.add_parser("reconcile")
    invoice.add_argument("folder", type=Path)
    invoice.add_argument("--job-id", required=True)
    invoice.add_argument("--invoice-microusd", type=int, required=True)
    args = parser.parse_args()
    if args.action == "reconcile":
        result = reconcile(args.folder, args.job_id, args.invoice_microusd)
        print(json.dumps(result))
        if result["variance_microusd"] > 0:
            raise SystemExit("Billed amount exceeded reservation")
        return
    if args.action != "status":
        spec = plan(
            args.model, args.budget_microusd, getattr(args, "file_id", None), getattr(args, "rates", None)
        )
        if args.approve is None:
            print(json.dumps({"sha256": digest(spec), "plan": spec}, indent=2))
            return
        if not args.ledger or not args.ledger.is_dir() or args.ledger.stat().st_mode & 0o077:
            parser.error("Use a persistent private ledger directory with mode 0700")
    key = os.environ.get("TOGETHER_API_KEY")
    if not key or os.environ.get("FOUNDRY_ALLOW_TOGETHER") != "true":
        parser.error("BLOCKED_EXTERNAL: authorized provider access required")
    with httpx.Client(
        base_url=ORIGIN,
        trust_env=False,
        follow_redirects=False,
        timeout=60,
        headers={"Authorization": f"Bearer {key}"},
    ) as client:
        result = (
            status(client, args.folder)
            if args.action == "status"
            else submit(client, spec, args.approve, args.ledger)
        )
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
