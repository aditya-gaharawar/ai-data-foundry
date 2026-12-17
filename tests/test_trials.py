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


def answer_row(job, answer):
    return {
        "custom_id": job["custom_id"],
        "response": {
            "status_code": 200,
            "body": {
                "model": job["body"]["model"],
                "choices": [{"message": {"content": answer}}],
                "usage": {"prompt_tokens": 4, "completion_tokens": 1, "total_tokens": 5},
            },
        },
    }


def test_resume_only_completed_requests(tmp_path, trials):
    jobs = trials.requests("trial")[:5]
    checkpoint = tmp_path / "progress"
    dest = tmp_path / "outputs"
    calls = []

    async def send(job):
        calls.append(job["custom_id"])
        if len(calls) == 3:
            raise TimeoutError
        return answer_row(job, "7")

    with pytest.raises(ExceptionGroup) as error:
        asyncio.run(trials.execute_shard(jobs, 1, send, dest, checkpoint))
    assert isinstance(error.value.exceptions[0], TimeoutError)
    assert not dest.exists() and len(list(checkpoint.iterdir())) == 2
    summary = asyncio.run(trials.execute_shard(jobs, 2, send, dest, checkpoint))
    assert summary == {"completed": 5, "resumed": 2}
    assert calls[3:] == [j["custom_id"] for j in jobs[2:]]
    assert [json.loads(line)["custom_id"] for line in dest.read_text().splitlines()] == [
        j["custom_id"] for j in jobs
    ]
    path = next(checkpoint.iterdir())
    data = json.loads(path.read_bytes())
    data["row"]["response"]["body"]["choices"][0]["message"]["content"] = "9"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="checksum"):
        asyncio.run(trials.execute_shard(jobs, 1, send, tmp_path / "fresh", checkpoint))


def test_paired_trial_shuffled_shards(tmp_path, trials):
    def files(model, misses):
        rows = [
            answer_row(job, "invalid" if i in misses else str(solve(task)))
            for i, (job, (_, _, task, _)) in enumerate(
                zip(trials.requests(model), trials.questions(model), strict=True)
            )
        ]
        paths = [tmp_path / (model + str(i)) for i in range(2)]
        for i, path in enumerate(paths):
            trials.write(path, reversed(rows[i::2]))
        return paths

    before = files("base", {0, 1, 2, 3})
    after = files("candidate", {3, 4})
    result = trials.compare("base", "candidate", before, after[::-1])
    assert result["paired"]["overall"] == {"gains": 3, "regressions": 1, "both_correct": 49, "both_wrong": 1}
    assert result["delta_percentage_points"] == 3.7037
    assert len(result["changed"]) == 4
    assert result["candidate"]["usage"]["total_tokens"] == 270
    with pytest.raises(ValueError, match="Incomplete"):
        trials.compare("base", "candidate", before, after[:1])
    with pytest.raises(ValueError, match="distinct"):
        trials.compare("base", "base", before, before)


def test_paired_interval_preserves_problem_clusters(trials):
    assert trials.paired_interval({"a": [1, 1, 1], "b": [1]}) == [100, 100]
    assert trials.paired_interval({"a": [1, 1, 1], "b": [-1, -1, -1]}) == [-100, 100]


def test_gpu_command_is_local_and_bounded(trials, tmp_path):
    from gpu_serve import command

    with pytest.raises(ValueError):
        command(tmp_path, "rev", 1, 32, 4096, 8000)
    (tmp_path / "config.json").write_text("{}")
    (tmp_path / "weights.safetensors").touch()
    args = command(tmp_path, "rev", 2, 32, 4096, 8000)
    assert args[args.index("--host") + 1] == "127.0.0.1"
    assert "--enable-chunked-prefill" in args and "--trust-remote-code" not in args
    assert args[args.index("--tensor-parallel-size") + 1] == "2"
    for params in [(0, 32, 4096, 8000), (2, 999, 4096, 8000), (2, 32, 0, 8000)]:
        with pytest.raises(ValueError):
            command(tmp_path, "rev", *params)


def test_external_recognition_excludes_unsupported_equations(trials, tmp_path):
    from benchmark_svamp import benchmark, examples, measure

    rows = [
        {"Body": "Inventory.", "Question": q, "Equation": eq}
        for q, eq in [
            ("sum", "( 2.0 + 3.0 )"),
            ("product", "( 2.0 * 7.0 )"),
            ("remaining", "( 8.0 - 2.0 )"),
            ("ratio", "( 8.0 / 2.0 )"),
            ("multi", "( ( 2.0 + 3.0 ) * 7.0 )"),
        ]
    ]
    test = list(examples(rows))
    assert [label for _, label, _ in test] == ["addition", "multiplication", "inventory"]
    assert test[-1][2] == [2, 8]
    assert measure(test, 17)["train_size"] > 0
    path = tmp_path / "svamp"
    path.write_text(json.dumps(rows))
    with pytest.raises(ValueError, match="revision"):
        benchmark(path)


def test_vllm_histogram_aggregation_and_reset(trials):
    import httpx

    async def sample(model):
        raw = """
vllm:iteration_tokens_total_count{engine="0",model_name="base"} 4.0
vllm:iteration_tokens_total_sum{engine="0",model_name="base"} 24.0
vllm:iteration_tokens_total_sum{model_name="base",engine="1"} 8.0
vllm:iteration_tokens_total_count{model_name="base",engine="1"} 2.0
vllm:iteration_tokens_total_sum{model_name="unrelated"} 1800
"""
        transport = httpx.MockTransport(lambda _: httpx.Response(200, text=raw))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            return await trials.engine_counters(client, model)

    start = {"count": 2, "sum": 8}
    end = asyncio.run(sample("base"))
    assert trials.engine_delta(start, end) == {
        "iterations": 4,
        "scheduled_tokens": 24,
        "tokens_per_iteration": 6,
    }
    assert trials.engine_delta(start, start)["tokens_per_iteration"] is None
    with pytest.raises(ValueError, match="restart"):
        trials.engine_delta(end, start)
    with pytest.raises(ValueError, match="Missing"):
        asyncio.run(sample("missing"))
