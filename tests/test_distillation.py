"""Protocol fixtures below test admission and arithmetic, never model performance."""

import hashlib
import json
import sys
from pathlib import Path

import httpx
import pytest
from foundry.distillation import certificate, exported, publish, reference, select, synthetic
from foundry.identity import prompt_key
from foundry.verification import Task


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import distill

    return distill


@pytest.fixture
def rights():
    return {
        "mode": "batch",
        "teacher": "operator/test-rev",
        "approval": "fixture-approval",
        "source_terms_version": "fixture",
        "policy_decision": "allow",
        "permitted_use": "distillation",
        "expires": "2099-01-01",
        "allow_prompt_transfer": True,
    }


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def test_certificate_rejects_right_number_from_wrong_calculation():
    task = Task("multiplication", 7, 23)
    for bad in ("161", "1*161=161", "7*20+2*3=161", "7*23=162", "7*2 3=161", "7*23=161\nextra", None):
        assert certificate(task, bad) is None
    assert certificate(task, "7 * 20 + 7 * 3 = 161") == "7*20+7*3=161"
    assert certificate(task, "23*7=161") == "23*7=161"
    assert certificate(Task("algebra", 3, 4, 19), "(19-4)/3=5") == "(19-4)/3=5"


def test_verified_upload_and_deduplication(tmp_path):
    (payload, task, _), second, third = list(synthetic(3, 14))

    def item(i):
        return dict(
            sample_id=str(i),
            dataset_version_id="version",
            payload=payload,
            content_hash=hashlib.sha256(
                json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            license_policy={"allowed_training_use": True},
            source_refs=[{"engine": "verified.text@1"}],
        )

    path = tmp_path / "source"

    def source(*items):
        path.write_text("".join(json.dumps(row) + "\n" for row in items))
        return list(exported(path, hashlib.sha256(path.read_bytes()).hexdigest()))

    examples, excluded = select([*source(item(1), item(2)), second, third], {second[1].identity()})
    assert examples[0].task == task and excluded == {"duplicate": 1, "benchmark": 1}
    with pytest.raises(ValueError, match="checksum"):
        list(exported(path, "0" * 64))
    for change in (
        {"license_policy": {}},
        {"content_hash": "fake"},
        {"dataset_version_id": "other"},
        {"sample_id": "1"},
    ):
        with pytest.raises(ValueError):
            source(item(1), item(2) | change)


def test_multilingual_sets_do_not_cross_splits(tmp_path):
    examples, _ = select(synthetic(200, 42), set())
    out = tmp_path / "data"
    report = publish(out, examples, {"parallel_languages": True})
    keys = {}
    for name, record in report["files"].items():
        path = out / name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == record["sha256"]
        if name != "audit.jsonl":
            keys[name] = [prompt_key({"prompt": r["messages"][1]["content"]}) for r in rows(path)]
    assert keys["train.jsonl"] == keys["additional-1.jsonl"] == keys["additional-2.jsonl"]
    assert (
        len({key for name in ("train.jsonl", "validation.jsonl", "test.jsonl") for key in keys[name]}) == 200
    )
    with pytest.raises(FileExistsError):
        publish(out, examples, {})


@pytest.mark.parametrize(
    "change",
    [
        {"expires": "2001-01-01"},
        {"allow_prompt_transfer": False},
        {"policy_decision": "deny"},
        {"permitted_use": "inference"},
        {"approval": ""},
        {"mode": "loopback", "origin": "http://example.org:8000"},
        {"mode": "https", "origin": "https://host"},
        {
            "mode": "https",
            "origin": "https://user:pass@host/path",
            "input_usd_per_million": 1,
            "output_usd_per_million": 2,
            "budget_microusd": 1000000,
        },
    ],
)
def test_policy_failures(cli, rights, change):
    with pytest.raises(ValueError):
        cli.Grant.model_validate(rights | change)


def response(model, value):
    return {
        "model": model,
        "choices": [
            {
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": value, "reasoning_content": "PRIVATE"},
            }
        ],
        "usage": {"prompt_tokens": 87, "completion_tokens": 8, "total_tokens": 95},
    }


def test_batch_workflow_and_threshold(cli, rights, tmp_path, monkeypatch):
    grant = tmp_path / "grant.json"
    grant.write_text(json.dumps(rights))

    def run(*args):
        monkeypatch.setattr(
            sys, "argv", ["distill", *map(str, args), "--grant", str(grant), "--count", "100"]
        )
        cli.main()

    prep = tmp_path / "prep"
    run("plan", prep)
    examples, _ = select(synthetic(100, 42), {task.identity() for _, task, _ in cli.cases()})
    train = {item.prompt: item for item in examples if item.split == "train"}
    jobs = rows(prep / "requests.jsonl")
    assert len(jobs) == len(train)
    replies = []
    for job in jobs:
        system, user = job["body"]["messages"]
        assert system["role"] == "system" and user["role"] == "user"
        item = train[user["content"]]
        body = response(rights["teacher"], reference(item.task) if replies else "999")
        replies.append({"custom_id": job["custom_id"], "response": {"body": body, "status_code": 200}})
    token = json.loads((prep / "plan.json").read_bytes())["plan_sha256"]
    batch = tmp_path / "responses.jsonl"
    dest = tmp_path / "output"
    for group, error in [(replies[:-1], "Incomplete"), (replies + [replies[0]], "Duplicate")]:
        batch.write_text("".join(json.dumps(x) + "\n" for x in group))
        with pytest.raises(ValueError, match=error):
            run("import", dest, "--responses", batch, "--approve", token)
        assert not dest.exists()
    batch.write_text("".join(json.dumps(x) + "\n" for x in reversed(replies)))
    with pytest.raises(SystemExit):
        run("import", dest, "--responses", batch, "--approve", token, "--minimum", 1)
    run("import", dest, "--responses", batch, "--approve", token)
    assert len(rows(dest / "train.jsonl")) == len(train) - 1
    assert sum("rejected" in r for r in rows(dest / "audit.jsonl")) == 1
    assert all(b"PRIVATE" not in p.read_bytes() for p in dest.iterdir())
    with pytest.raises(ValueError, match="Insufficient"):
        publish(tmp_path / "empty", examples, {}, dict.fromkeys(i.key for i in train.values()))
    assert not (tmp_path / "empty").exists()


def test_remote_usage_and_ambiguous_post(cli, rights, tmp_path):
    grant = cli.Grant.model_validate(
        rights
        | {
            "mode": "https",
            "origin": "https://provider.example",
            "input_usd_per_million": 1,
            "output_usd_per_million": 2,
            "budget_microusd": 1000000,
        }
    )
    examples, _ = select(synthetic(12, 42), set())
    train = [item for item in examples if item.split == "train"]
    with pytest.raises(ValueError, match="budget"):
        cli.plan(examples, {}, grant.model_copy(update={"budget_microusd": 1}), 90)
    jobs, reserves, report = cli.plan(examples, {}, grant, 90)
    index = {job["custom_id"]: item for job, item in zip(jobs, train, strict=True)}
    calls = []

    def handler(request):
        assert request.url.path == "/v1/chat/completions"
        calls.append(request)
        if len(calls) > 1:
            raise httpx.ReadTimeout("ambiguous")
        return httpx.Response(200, json=response(grant.teacher, reference(train[0].task)))

    with pytest.raises(ValueError, match="origin"):
        cli.live(grant, jobs, index, reserves, report, tmp_path, 2)
    with httpx.Client(base_url=grant.origin, transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(httpx.ReadTimeout):
            cli.execute(client, tmp_path, grant, jobs, index, reserves, 2)
        with pytest.raises(FileExistsError):
            cli.execute(client, tmp_path, grant, jobs, index, reserves, 2)
    assert len(calls) == 2
    saved = json.loads((tmp_path / (jobs[0]["custom_id"] + ".json")).read_text())
    assert saved["record"]["cost_microusd"] == 103
    assert "PRIVATE" not in str(saved)


def test_loopback_resume_without_model_replay(cli, rights, tmp_path, monkeypatch):
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    examples, _ = select(synthetic(16, 47), set())
    train = [item for item in examples if item.split == "train"]
    answers = {item.prompt: reference(item.task) for item in train}
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == "/v1/chat/completions"
            assert self.headers.get("Authorization") == "Bearer fixture-token"
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert body["max_completion_tokens"] == cli.LIMIT
            prompt = body["messages"][1]["content"]
            calls.append(prompt)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(response(body["model"], answers[prompt])).encode())

    monkeypatch.setenv("FOUNDRY_INFERENCE_TOKEN", "fixture-token")
    tmp_path.chmod(0o700)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        grant = cli.Grant.model_validate(
            rights
            | {
                "mode": "loopback",
                "origin": f"http://127.0.0.1:{server.server_port}",
                "token_field": "max_completion_tokens",
            }
        )
        jobs, reserves, report = cli.plan(examples, {}, grant, 90)
        index = {j["custom_id"]: item for j, item in zip(jobs, train, strict=True)}
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            records = cli.live(grant, jobs, index, reserves, report, tmp_path, 3)
        finally:
            server.shutdown()
            thread.join()
    assert sorted(calls) == sorted(answers)
    assert all(r["equation"] for r in records)
    assert cli.live(grant, jobs, index, reserves, report, tmp_path, 3) == records
    saved = tmp_path / report["plan_sha256"] / (jobs[0]["custom_id"] + ".json")
    saved.write_text('{"sha256":"bad","record":{}}')
    with pytest.raises(ValueError, match="Corrupt"):
        cli.live(grant, jobs, index, reserves, report, tmp_path, 3)
