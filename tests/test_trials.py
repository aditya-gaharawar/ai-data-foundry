"""Offline protocol checks. No model scores are reported by these fixtures."""

import asyncio
import json
from pathlib import Path

import pytest
from foundry.curriculum import solve


@pytest.fixture
def trials(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import model_trials

    return model_trials


def test_split_jobs_and_disjoint_training(tmp_path, trials):
    dest = tmp_path / "trial"
    manifest = trials.prepare(dest, "test-model", 1000, 42, 4)
    assert manifest["questions"] == 54 and manifest["training_rows"] > 0
    jobs = [json.loads(x) for path in dest.glob("requests-*.jsonl") for x in path.read_text().splitlines()]
    assert len(jobs) == len({j["custom_id"] for j in jobs}) == 54
    assert all([m["role"] for m in job["body"]["messages"]] == ["system", "user"] for job in jobs)
    prompts = {job["body"]["messages"][-1]["content"] for job in jobs}
    training = [json.loads(line) for line in (dest / "training.jsonl").read_text().splitlines()]
    assert not prompts.intersection(r["messages"][1]["content"] for r in training)
    assert training == list(trials.training(1000, 42))


def test_inflight_window_refills_before_slow_call_finishes(trials):
    async def exercise():
        ready = asyncio.Event()
        active = peak = 0

        async def work(i):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            if i == 0:
                await asyncio.wait_for(ready.wait(), timeout=2)
            if i == 5:
                ready.set()
            active -= 1
            return i

        result = await trials.dispatch(list(range(6)), 2, work)
        assert sorted(result) == list(range(6)) and result[-1] == 0 and peak == 2

    asyncio.run(exercise())


def test_offline_scoring_order_integrity_and_usage(tmp_path, trials):
    rows = []
    for uid, _, task, _ in trials.questions("test-model"):
        body = {
            "model": "test-model",
            "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
            "choices": [{"message": {"content": str(solve(task))}}],
        }
        rows.append({"custom_id": uid, "response": {"status_code": 200, "body": body}})
    rows[-1]["response"]["body"]["choices"][0]["message"]["content"] = "I don't know"
    path = tmp_path / "fixture"
    trials.write(path, reversed(rows))
    result = trials.score("test-model", [path])
    assert result["scores"]["overall"] == {"correct": 53, "invalid": 1, "total": 54}
    assert result["usage"]["total_tokens"] == 648
    with pytest.raises(ValueError, match="duplicate"):
        trials.score("test-model", [path, path])
    short = tmp_path / "partial"
    trials.write(short, rows[:-1])
    with pytest.raises(ValueError, match="Incomplete"):
        trials.score("test-model", [short])
    rows[0]["response"]["body"]["model"] = "different"
    other = tmp_path / "other"
    trials.write(other, rows)
    with pytest.raises(ValueError, match="revision"):
        trials.score("test-model", [other])


def test_reject_changed_evaluation_file(tmp_path, trials):
    path = tmp_path / "test.jsonl"
    path.write_text("{}\n")
    with pytest.raises(ValueError, match="Unexpected GSM8K"):
        trials.prepare(tmp_path / "trial", "test-model", 100, 17, 2, path)
    assert not (tmp_path / "trial").exists()


def test_completed_batch_gate(trials):
    job = {
        "id": "batch_1",
        "endpoint": "/v1/chat/completions",
        "status": "completed",
        "request_counts": {"failed": 0},
        "output_file_id": "file-123",
    }
    assert trials.completed_file(job, "batch_1") == "file-123"
    for change in (
        {"status": "expired"},
        {"id": "batch_2"},
        {"endpoint": "/other"},
        {"request_counts": {"failed": 1}},
        {"output_file_id": "file-../wrong"},
    ):
        with pytest.raises(ValueError):
            trials.completed_file({**job, **change}, "batch_1")
