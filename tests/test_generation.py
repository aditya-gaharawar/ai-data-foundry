import pytest
from foundry.verification import Task, assess


def test_verified_repair():
    task = Task("multiplication", 12, 5)
    with pytest.raises(ValueError):
        assess(task, "61", retries=0)
    answer, proof = assess(task, "61")
    assert answer == "60" and proof["original"] == "61" and proof["repairs"] == 1
    for value in ["060", "60.0", "٦٠", "1+59", "", "9" * 5000]:
        assert not task.accepts(value)


def test_verification_identity():
    assert Task("addition", 2, 4).identity() == Task("addition", 4, 2).identity()
    assert Task("inventory", 5, 3).identity() != Task("inventory", 3, 5).identity()


def test_curriculum():
    from foundry.curriculum import Curriculum, generate, metrics
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Curriculum(topics={"algebra": 0})
    plan = Curriculum(languages={"hi": 2, "en": 1, "hinglish": 1})
    rows = generate(plan, 120, 42)
    assert rows == generate(plan, 120, 42)
    report = metrics(rows)
    assert report["languages"] == {"hi": 60, "en": 30, "hinglish": 30}
    assert len(report["topics"]) == 6
    assert report["verified"] == 120
    rows[0]["response"] = "9999999999"
    assert metrics(rows)["verified"] == 119


def test_dense_plan():
    from foundry.curriculum import Curriculum, generate

    rows = generate(Curriculum(topics={"addition": 1}, difficulty={"foundation": 1}), 10000, 1)
    assert len({tuple(sorted(r["operands"])) for r in rows}) == 10000


def test_prompt_keys():
    from foundry.curriculum import render
    from foundry.identity import prompt_key

    for name in ["multiplication", "algebra", "geometry", "motion", "inventory", "addition"]:
        keys = {prompt_key({"prompt": render(Task(name, 12, 5), lang)}) for lang in ["en", "hi", "hinglish"]}
        keys.update(
            prompt_key({"prompt": render(Task(name, 12, 5), lang, 1)}) for lang in ["en", "hi", "hinglish"]
        )
        assert len(keys) == 1
    assert prompt_key({"prompt": "What is 12 × 5?"}) == prompt_key(
        {"prompt": "The product of 5 and 12", "response": "wrong"}
    )
    assert prompt_key({"prompt": "Example 3: What is 4 + 8?"}) == prompt_key({"prompt": "8+4"})
    assert prompt_key({"prompt": "3+4"}) != prompt_key({"prompt": "3×4"})


def test_export_verified_shards(tmp_path):
    import hashlib
    import json

    from foundry.curriculum import Curriculum, generate
    from foundry.training import convert, export

    rows = [
        {
            "sample_id": str(i),
            "dataset_version_id": "v",
            "source_refs": [{"engine": "verified.text@1"}],
            "license_policy": {"allowed_training_use": True},
            "payload": payload,
        }
        for i, payload in enumerate(generate(Curriculum(), 20, 8))
    ]
    for row in rows:
        item = convert(row, "dpo")
        assert item["chosen"] != item["rejected"]
        assert convert(row, "sft")["messages"][1]["content"] == convert(row, "reward")["ground_truth"]
    path = tmp_path / "source"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    with pytest.raises(ValueError):
        export(path, tmp_path / "bad", "sft", "bad")
    assert not (tmp_path / "bad").exists()
    report = export(path, tmp_path / "data", "dpo", hashlib.sha256(path.read_bytes()).hexdigest(), 7)
    assert [s["count"] for s in report["shards"]] == [7, 7, 6]
    rows[0]["payload"]["response"] = "wrong"
    with pytest.raises(ValueError):
        convert(rows[0], "sft")


def test_recommendation_never_copies_holdout_text():
    from foundry.curriculum import recommend

    result = recommend(
        [
            {"name": "algebra", "correct": 1, "total": 10},
            {"name": "motion", "correct": 9, "total": 10},
            {"name": "copied answer", "correct": 0, "total": 10},
        ]
    )
    assert result == {"algebra": 450, "motion": 50}


def test_drop_conserves_energy_until_impact():
    from math import sqrt

    from foundry.blender_runtime import drop_state

    for t in (0, 0.1, 0.2, 0.3):
        z, v, hits = drop_state(t, 0.5)
        assert hits == 0 and 9.81 * (z - 0.5) + v * v / 2 == pytest.approx(9.81 * 0.75)
    z, v, hits = drop_state(sqrt(1.5 / 9.81), 0.5)
    assert hits == 1 and z == pytest.approx(0.5) and v == pytest.approx(0.6 * sqrt(1.5 * 9.81))
    assert drop_state(10, 0.5)[:2] == (0.5, 0.0)


def test_inventory_replay_detects_changed_observations():
    from foundry.curriculum import Curriculum, generate, metrics
    from foundry.trajectories import replay

    rows = generate(Curriculum(topics={"inventory": 1}), 1, 19)
    task = Task("inventory", *rows[0]["operands"])
    trace = rows[0]["trajectory"]
    assert replay(task, trace) and trace["final_units"] == int(rows[0]["response"])
    trace["steps"][0]["observation"]["units"] += 1
    assert not replay(task, trace) and metrics(rows)["verified"] == 0


def test_algebra_answers_are_independent_and_reversible():
    from foundry.curriculum import Curriculum, generate
    from foundry.identity import prompt_key

    rows = generate(Curriculum(topics={"algebra": 1}), 100, 71)
    assert sum(row["operands"][0] == int(row["response"]) for row in rows) < 5
    for row in rows:
        a, b, c = row["operands"]
        assert a * int(row["response"]) + b == c
    assert prompt_key({"prompt": "Solve 4x + 3 = 11 for x."}) != prompt_key(
        {"prompt": "Solve 4x + 3 = 15 for x."}
    )


def test_wording_preserves_problem_and_export():
    from foundry.curriculum import BANKS, Curriculum, generate, metrics, render
    from foundry.identity import prompt_key
    from foundry.training import verified

    classic = Curriculum(languages={"en": 1, "hi": 1, "hinglish": 1})
    varied = classic.model_copy(update={"wording": "varied"})
    rows = generate(varied, 360, 82)
    assert rows == generate(varied, 360, 82)
    assert metrics(rows)["verified"] == 360
    assert {r["variant"] for r in rows} == set(range(len(BANKS)))
    for topic in classic.topics:
        for language in classic.languages:
            variants = [r["variant"] for r in rows if r["tags"][:2] == [topic, language]]
            counts = [variants.count(i) for i in range(len(BANKS))]
            assert max(counts) - min(counts) <= 1
    for old, new in zip(generate(classic, 360, 82), rows, strict=True):
        assert old["variant"] in (0, 1)
        assert prompt_key(old) == prompt_key(new)
        assert all(old[k] == new[k] for k in old if k not in {"variant", "prompt"})
    for topic in classic.topics:
        task = Task(topic, 8, 2, 26 if topic == "algebra" else None)
        canonical = prompt_key({"prompt": render(task, "en")})
        for lang in classic.languages:
            for i in range(len(BANKS)):
                assert prompt_key({"prompt": render(task, lang, i)}) == canonical
    record = {
        "payload": next(r for r in rows if r["variant"] == 3),
        "license_policy": {"allowed_training_use": True},
        "source_refs": [{"engine": "verified.text@1"}],
    }
    assert verified(record).accepts(record["payload"]["response"])
    for invalid in (-1, True, 0.0, len(BANKS)):
        record["payload"]["variant"] = invalid
        with pytest.raises(ValueError, match="Unknown template"):
            verified(record)
