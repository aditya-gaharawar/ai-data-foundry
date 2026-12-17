import json
from pathlib import Path

import pytest
from foundry.distillation import reference
from foundry.identity import task_key
from foundry.verification import Task


@pytest.fixture
def campaign(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import research_loop as loop

    rounds = []
    models = [{"id": f"weights-v{i}", "weights_sha256": str(i) * 64} for i in (1, 2, 3)]
    for i, operands in enumerate(([955_001, 330_221], [955_002, 330_222])):
        path = tmp_path / f"holdout-{i}.jsonl"
        path.write_text(
            json.dumps(
                {
                    "topic": "addition",
                    "language": "en",
                    "difficulty": "advanced",
                    "operands": operands,
                    "prompt": f"Two shipments contain {operands[0]} and {operands[1]} bolts. What arrived in total?",
                }
            )
            + "\n"
        )
        rounds.append(
            {
                "baseline": models[i],
                "candidate": models[i + 1],
                "holdout": path.name,
                "holdout_sha256": loop.digest(path.read_bytes()),
            }
        )
    config = tmp_path / "campaign.json"
    config.write_text(
        json.dumps(
            {
                "protocol": loop.PROTOCOL,
                "base": {"count": 300, "seed": 42},
                "budget": {"rows": 8, "rows_per_round": 5, "evaluation_tokens": 10000},
                "rounds": rounds,
            }
        )
    )
    return loop, config


def results(path, loop, items, model, *, held=False, succeeds=False):
    records = []
    for item in items:
        job = loop.request(item, model, loop.literal) if held else loop.request(item, model)
        body = {
            "model": model,
            "usage": {"prompt_tokens": 40, "completion_tokens": 4, "total_tokens": 44},
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": reference(item.task) if succeeds else "0"},
                }
            ],
        }
        records.append({"custom_id": job["custom_id"], "response": {"status_code": 200, "body": body}})
    loop.write(path, list(reversed(records)))
    return path


def test_round_can_continue_only_with_approved_result_and_new_budget(tmp_path, campaign):
    loop, config = campaign
    first = loop.workspace(config, 1, [])
    diagnosis = results(tmp_path / "diagnosis.jsonl", loop, first[3], "weights-v1")
    plan = loop.proposal(first, diagnosis, 1)
    pack = tmp_path / "dataset"
    with pytest.raises(ValueError, match="Approval"):
        loop.generate_pack(first, plan, "0" * 64, pack)
    assert not pack.exists()
    manifest = loop.generate_pack(first, plan, loop.seal(plan), pack)
    assert manifest["files"]["train.jsonl"]["count"] == 5
    assert "test.jsonl" not in manifest["files"]
    baseline = results(tmp_path / "before.jsonl", loop, first[4], "weights-v1", held=True)
    candidate = results(tmp_path / "after.jsonl", loop, first[4], "weights-v2", held=True, succeeds=True)
    report = loop.compare(first, plan, pack, baseline, candidate)
    assert report["paired"] == {"improved": 1, "regressed": 0}
    assert report["decision"] == "review_for_next_round"
    saved = tmp_path / "result.json"
    loop.save(saved, report)
    with pytest.raises(ValueError, match="approved"):
        loop.workspace(config, 2, [(saved, "0" * 64)])
    second = loop.workspace(config, 2, [(saved, loop.seal(report))])
    assert set(report["generated_keys"]) <= second[5]
    assert task_key(Task("addition", 955_002, 330_222)) in first[5]
    diagnosis2 = results(tmp_path / "diagnosis2.jsonl", loop, second[3], "weights-v2")
    plan2 = loop.proposal(second, diagnosis2, 2)
    assert sum(plan2["quotas"].values()) == 3
    assert plan2["rows_remaining_after"] == 0
    (pack / "train.jsonl").write_text("tampered\n")
    with pytest.raises(ValueError, match="checksum"):
        loop.compare(first, plan, pack, baseline, candidate)


def test_changed_holdout_and_reused_holdout_fail_closed(campaign):
    loop, config = campaign
    doc = json.loads(config.read_text())
    doc["rounds"][1]["holdout"] = doc["rounds"][0]["holdout"]
    config.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="checksum"):
        loop.workspace(config, 1, [])
    doc["rounds"][1]["holdout_sha256"] = doc["rounds"][0]["holdout_sha256"]
    config.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="overlap"):
        loop.workspace(config, 1, [])


def test_invalid_comparisons_do_not_promote(tmp_path, campaign):
    loop, config = campaign
    context = loop.workspace(config, 1, [])
    diagnosis = results(tmp_path / "diagnosis.jsonl", loop, context[3], "weights-v1")
    plan = loop.proposal(context, diagnosis, 1)
    pack = tmp_path / "dataset"
    loop.generate_pack(context, plan, loop.seal(plan), pack)
    baseline = results(tmp_path / "before.jsonl", loop, context[4], "weights-v1", held=True, succeeds=True)
    candidate = results(tmp_path / "after.jsonl", loop, context[4], "weights-v2", held=True)
    report = loop.compare(context, plan, pack, baseline, candidate)
    assert report["paired"] == {"improved": 0, "regressed": 1}
    assert report["decision"] == "stop_for_review"
    assert report["regressed_slices"] == ["practice/addition/en/advanced"]
    smaller = {**plan, "evaluation_tokens_remaining_before_comparison": 1}
    limited_pack = tmp_path / "limited-dataset"
    loop.generate_pack(context, smaller, loop.seal(smaller), limited_pack)
    with pytest.raises(ValueError, match="remaining"):
        loop.compare(context, smaller, limited_pack, baseline, candidate)


def test_cli_creates_answer_free_requests_and_auditable_training_pack(tmp_path, campaign, monkeypatch):
    loop, config = campaign
    requests = tmp_path / "requests"
    config_doc = json.loads(config.read_text())
    del config_doc["rounds"][0]["candidate"]["weights_sha256"]
    config.write_text(json.dumps(config_doc))

    def run(action, output, *args):
        monkeypatch.setattr(
            "sys.argv", ["research_loop.py", action, str(config), str(output), *map(str, args)]
        )
        loop.main()

    run("prepare", requests)
    job = json.loads((requests / "baseline.jsonl").read_text().splitlines()[0])
    assert [m["role"] for m in job["body"]["messages"]] == ["system", "user"]
    assert "1285222" not in job["body"]["messages"][1]["content"]
    ctx = loop.workspace(config, 1, [])
    incoming = results(tmp_path / "diagnosis.jsonl", loop, ctx[3], "weights-v1")
    plan_file = tmp_path / "plan.json"
    run("plan", plan_file, "--diagnosis", incoming)
    approval = loop.seal(json.loads(plan_file.read_text()))
    pack = tmp_path / "pack"
    run("generate", pack, "--diagnosis", incoming, "--approve", approval)
    before = results(tmp_path / "before.jsonl", loop, ctx[4], "weights-v1", held=True)
    after = results(tmp_path / "after.jsonl", loop, ctx[4], "weights-v2", held=True, succeeds=True)
    report = tmp_path / "comparison.json"
    run(
        "compare",
        report,
        "--diagnosis",
        incoming,
        "--pack",
        pack,
        "--baseline",
        before,
        "--candidate",
        after,
        "--candidate-weights",
        "2" * 64,
    )
    doc = json.loads(report.read_text())
    assert doc["candidate"]["model"]["weights_sha256"] == "2" * 64
    assert doc["paired"] == {"improved": 1, "regressed": 0}


def test_matched_trial_gates_and_matches_two_arms(tmp_path, campaign):
    loop, config = campaign
    doc = json.loads(config.read_text())
    doc["minimum_holdout"] = 1  # tiny fixture, not publication evidence
    doc["matched_training"] = {
        "seed": 19,
        "steps": 5,
        "tokens": 1024,
        "recipe_sha256": "d" * 64,
        "common_data_sha256": "e" * 64,
    }
    for i, spec in enumerate(doc["rounds"], 1):
        spec["control"] = {"id": f"balanced-{i}", "weights_sha256": "a" * 64}
    # The second round inherits the actual hash from the approved first-round result.
    del doc["rounds"][0]["candidate"]["weights_sha256"]
    del doc["rounds"][1]["baseline"]["weights_sha256"]
    config.write_text(json.dumps(doc))
    context = loop.workspace(config, 1, [])
    diagnosis = results(tmp_path / "diagnosis.jsonl", loop, context[3], "weights-v1")
    plan = loop.proposal(context, diagnosis, 1)
    assert sum(plan["quotas"].values()) == sum(plan["balanced_quotas"].values()) == 2
    pack = tmp_path / "packs"
    manifests = loop.generate_pack(context, plan, loop.seal(plan), pack)
    contract = json.loads((pack / "training-contract.json").read_text())
    assert (
        contract["arms"]["balanced"]["practice_sha256"]
        == manifests["balanced"]["files"]["train.jsonl"]["sha256"]
    )
    receipts = {
        label: {
            **doc["matched_training"],
            "base_weights_sha256": "1" * 64,
            "model_weights_sha256": weights * 64,
            "practice_sha256": contract["arms"][label]["practice_sha256"],
        }
        for label, weights in (("targeted", "2"), ("balanced", "a"))
    }
    receipt_path = tmp_path / "receipts.json"
    receipt_path.write_text(json.dumps(receipts))
    first = results(tmp_path / "before.jsonl", loop, context[4], "weights-v1", held=True)
    target = results(tmp_path / "target.jsonl", loop, context[4], "weights-v2", held=True, succeeds=True)
    control = results(tmp_path / "control.jsonl", loop, context[4], "balanced-1", held=True)
    matched = {"control_path": control, "training_receipts": receipt_path}
    report = loop.compare(context, plan, pack, first, target, "2" * 64, **matched)
    assert report["targeted_vs_balanced"] == {"improved": 1, "regressed": 0}
    assert set(report["control"]["generated_keys"]).isdisjoint(report["generated_keys"])
    assert report["evaluation_tokens"] == 44 * (len(context[3]) + 3)
    report_path = tmp_path / "matched-result.json"
    loop.save(report_path, report)
    next_state = loop.workspace(config, 2, [(report_path, loop.seal(report))])
    assert next_state[2]["baseline"]["weights_sha256"] == "2" * 64
    assert next_state[-1][0] == 4
    assert set(report["control"]["generated_keys"]) <= next_state[5]

    tie = results(tmp_path / "tie.jsonl", loop, context[4], "balanced-1", held=True, succeeds=True)
    tied = loop.compare(context, plan, pack, first, target, "2" * 64, **{**matched, "control_path": tie})
    assert tied["decision"] == "stop_for_review"
    receipts["balanced"]["tokens"] += 1
    receipt_path.write_text(json.dumps(receipts))
    with pytest.raises(ValueError, match="training contract"):
        loop.compare(context, plan, pack, first, target, "2" * 64, **matched)
