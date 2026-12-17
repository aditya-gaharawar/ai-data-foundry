"""Build checked chat datasets from Foundry or approved OpenAI-compatible teachers."""

import argparse
import json
import os
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from urllib.parse import urlsplit

import httpx
from benchmark_answers import cases
from foundry.distillation import certificate, exported, publish, select, synthetic
from managed_trials import call, charge, digest, receipt
from model_trials import validated_response, write
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

LIMIT = 96
ROUTE = "/v1/chat/completions"


class Grant(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False, hide_input_in_errors=True
    )
    teacher: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_./:-]{0,199}$")
    source_terms_version: str = Field(min_length=1, max_length=160)
    approval: str = Field(min_length=8, max_length=200)
    permitted_use: Literal["distillation"]
    policy_decision: Literal["allow"]
    expires: date
    allow_prompt_transfer: StrictBool
    mode: Literal["loopback", "https", "batch"]
    origin: str = ""
    token_field: Literal["max_tokens", "max_completion_tokens"] = "max_tokens"
    input_usd_per_million: Decimal = Field(default=Decimal(0), ge=0, le=100000)
    output_usd_per_million: Decimal = Field(default=Decimal(0), ge=0, le=100000)
    budget_microusd: int = Field(default=0, strict=True, ge=0, le=10**12)

    def check_date(self):
        if self.expires < datetime.now(UTC).date():
            raise ValueError("Expired distillation approval")

    @model_validator(mode="after")
    def validate_permissions(self):
        self.check_date()
        if not self.allow_prompt_transfer:
            raise ValueError("Prompt transfer is not approved")
        if self.mode == "loopback":
            if (
                not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{4,5}", self.origin)
                or urlsplit(self.origin).port < 1024
            ):
                raise ValueError("Expected loopback HTTP on a nonprivileged port")
        elif self.mode == "https":
            if not re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::[0-9]{1,5})?", self.origin):
                raise ValueError("Use an HTTPS origin without credentials or paths")
            if min(self.input_usd_per_million, self.output_usd_per_million, self.budget_microusd) <= 0:
                raise ValueError("Remote inference requires positive rates and budget")
        elif self.origin:
            raise ValueError("Batch import takes no origin")
        if self.mode != "https" and any(
            (self.input_usd_per_million, self.output_usd_per_million, self.budget_microusd)
        ):
            raise ValueError("Only HTTPS runs support metered inference")
        return self

    def price(self, prompt, completion):
        return charge(prompt, completion, (self.input_usd_per_million, self.output_usd_per_million))


def plan(examples, source, grant, minimum):
    jobs = []
    reserves = {}
    for item in examples:
        if item.split != "train":
            continue
        body = {"model": grant.teacher, "messages": item.messages, grant.token_field: LIMIT, "temperature": 0}
        uid = digest(body)
        jobs.append({"method": "POST", "url": ROUTE, "custom_id": uid, "body": body})
        reserves[uid] = grant.price(256 + sum(len(m["content"].encode()) for m in item.messages), LIMIT)
    if not jobs or not 1 <= minimum <= 100:
        raise ValueError("Require training rows and minimum acceptance of 1 to 100 percent")
    total = sum(reserves.values())
    if total > grant.budget_microusd:
        raise ValueError("Inference estimate exceeds approved budget")
    report = {
        **source,
        "rights": grant.model_dump(mode="json"),
        "requests": len(jobs),
        "requests_sha256": digest(jobs),
        "reserved_microusd": total,
        "minimum_accept_percent": minimum,
    }
    return jobs, reserves, {**report, "plan_sha256": digest(report)}


def assess(row, item, grant):
    value, usage = validated_response(row, grant.teacher)
    prompt, output = usage["prompt_tokens"], usage["completion_tokens"]
    if prompt + output != usage["total_tokens"] or output > LIMIT or prompt == 0:
        raise ValueError("Invalid teacher usage")
    choices = row["response"]["body"]["choices"]
    if len(choices) != 1:
        raise ValueError("Expected exactly one teacher response")
    choice = choices[0]
    message = choice["message"]
    valid = (
        message.get("role") == "assistant"
        and choice.get("finish_reason") == "stop"
        and not message.get("refusal")
        and not message.get("tool_calls")
    )
    return {
        "key": item.key,
        "equation": certificate(item.task, value) if valid else None,
        "usage": usage,
        "cost_microusd": grant.price(prompt, output),
    }


def imported(path, grant, index):
    seen = set()
    with path.open("rb") as stream:
        while line := stream.readline(65537):
            if len(line) > 65536:
                raise ValueError("Oversized batch record")
            row = json.loads(line)
            uid = row["custom_id"]
            if uid not in index or uid in seen:
                raise ValueError("Duplicate or unexpected teacher response")
            seen.add(uid)
            yield assess(row, index[uid], grant)
    if seen != set(index):
        raise ValueError("Incomplete teacher batch")


def execute(client, folder, grant, jobs, index, reserves, concurrency):
    def one(job):
        uid = job["custom_id"]
        saved = folder / (uid + ".json")
        if saved.is_symlink():
            raise ValueError("Invalid teacher receipt")
        if saved.exists():
            result = json.loads(saved.read_bytes())
            if result["sha256"] != digest(result["record"]) or result["record"]["key"] != index[uid].key:
                raise ValueError("Corrupt teacher receipt")
            record = result["record"]
        else:
            grant.check_date()
            if grant.mode == "https":
                # An ambiguous paid POST is never safe to replay automatically.
                receipt(folder, uid + ".pending", {"reserved_microusd": reserves[uid]})
            body = call(client, ROUTE, job["body"])
            record = assess({"response": {"status_code": 200, "body": body}}, index[uid], grant)
            receipt(folder, saved.name, {"sha256": digest(record), "record": record})
        if record["cost_microusd"] > reserves[uid]:
            raise ValueError("Usage above reservation, reconcile before continuing")
        return record

    if grant.mode == "https":
        # Never queue the next charge until the previous receipt has passed reconciliation.
        return [one(job) for job in jobs]
    if not 1 <= concurrency <= 32:
        raise ValueError("Use 1 to 32 local requests")
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        return list(pool.map(one, jobs))


def live(grant, jobs, index, reserves, report, ledger, concurrency):
    if not ledger or not ledger.is_dir() or ledger.stat().st_mode & 0o077:
        raise ValueError("Provide a persistent private --ledger directory (0700)")
    if grant.mode == "https":
        if os.getenv("FOUNDRY_TEACHER_ORIGIN") != grant.origin:
            raise ValueError("Teacher origin is not operator-approved")
        token = os.getenv("FOUNDRY_TEACHER_KEY")
    else:
        token = os.getenv("FOUNDRY_INFERENCE_TOKEN")
    if not token:
        raise ValueError("BLOCKED_EXTERNAL: missing operator token")
    folder = ledger / report["plan_sha256"]
    if folder.is_symlink():
        raise ValueError("Use a private reservation directory")
    if not folder.exists():
        folder.mkdir(mode=0o700)
        receipt(folder, "reservation.json", report)
    elif json.loads((folder / "reservation.json").read_bytes()) != report:
        raise ValueError("Reservation mismatch")
    with httpx.Client(
        base_url=grant.origin,
        headers={"Authorization": f"Bearer {token}"},
        trust_env=False,
        follow_redirects=False,
        timeout=90,
    ) as client:
        return execute(client, folder, grant, jobs, index, reserves, concurrency)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["baseline", "plan", "run", "import"])
    parser.add_argument("destination", type=Path)
    parser.add_argument("--parallel-languages", action="store_true")
    parser.add_argument("--source", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--grant", type=Path)
    parser.add_argument("--approve")
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--responses", type=Path)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--minimum", type=int, default=90, help="Minimum percentage accepted")
    args = parser.parse_args()
    if args.destination.exists() or args.destination.is_symlink() or not args.destination.parent.is_dir():
        parser.error("Use a fresh output directory in an existing parent")
    if bool(args.source) != bool(args.sha256):
        parser.error("Supply both --source and --sha256")
    if args.source:
        rows = exported(args.source, args.sha256)
        source = {"source_sha256": args.sha256}
    else:
        rows = synthetic(args.count, args.seed)
        source = {"seed": args.seed, "count": args.count}
    source["parallel_languages"] = args.parallel_languages
    examples, source["excluded"] = select(rows, {task.identity() for _, task, _ in cases()})
    source["problems_sha256"] = digest([item.key for item in examples])
    if args.mode == "baseline":
        if args.grant or args.approve or args.responses:
            parser.error("Baseline generation uses no teacher")
        print(json.dumps(publish(args.destination, examples, source)))
        return
    if not args.grant:
        parser.error("Supply an approved --grant")
    grant = Grant.model_validate_json(args.grant.read_bytes())
    jobs, reserves, report = plan(examples, source, grant, args.minimum)
    if args.mode == "plan":
        with TemporaryDirectory(dir=args.destination.parent) as tmp:
            folder = Path(tmp)
            write(folder / "requests.jsonl", jobs)
            receipt(folder, "plan.json", report)
            folder.rename(args.destination)
        print(json.dumps(report))
        return
    if args.approve != report["plan_sha256"]:
        parser.error("Review the matching plan and supply --approve with its exact digest")
    index = {
        job["custom_id"]: item
        for job, item in zip(jobs, (e for e in examples if e.split == "train"), strict=True)
    }
    if args.mode == "import":
        if not args.responses or grant.mode != "batch":
            parser.error("Use a batch grant with --responses")
        records = list(imported(args.responses, grant, index))
    else:
        if grant.mode == "batch" or args.responses:
            parser.error("Use a loopback or HTTPS grant for live inference")
        records = live(grant, jobs, index, reserves, report, args.ledger, args.concurrency)
    grant.check_date()
    usage = Counter()
    for record in records:
        usage.update(record["usage"])
    report.update(
        usage=usage,
        usage_microusd=sum(r["cost_microusd"] for r in records) if grant.mode == "https" else None,
    )
    answers = {r["key"]: r["equation"] for r in records}
    print(json.dumps(publish(args.destination, examples, report, answers, args.minimum)))


if __name__ == "__main__":
    main()
