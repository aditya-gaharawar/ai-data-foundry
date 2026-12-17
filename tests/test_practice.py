import json
from collections import Counter
from pathlib import Path

import pytest
from foundry.curriculum import Curriculum, metrics
from foundry.distillation import reference, synthetic
from foundry.identity import prompt_key
from foundry.practice import BALANCED, PREFIX, matches, practice_plan, practice_rows
from foundry.training import partition, verified


def groups(prefix=PREFIX):
    return [
        {"name": prefix + "algebra/hi/advanced", "correct": 0, "total": 10},
        {"name": prefix + "motion/en/expert", "correct": 5, "total": 10},
        {"name": prefix + "addition/hinglish/foundation", "correct": 10, "total": 10},
    ]


def test_joint_quotas_and_prior():
    weighted = practice_plan(groups(), 15, 30, 12)
    assert weighted["practice_counts"] == {"algebra/hi/advanced": 8, "motion/en/expert": 4}
    balanced = practice_plan(groups(BALANCED), 15, 30, 12)
    assert list(balanced["practice_counts"].values()) == [4, 4, 4]
    assert practice_plan(groups()[::-1], 15, 30, 12) == weighted
    assert practice_plan(groups(), 15, 30, 1000)["suggested_sample_count"] == 30
    assert practice_plan(groups(), 15, 30, 0)["practice_counts"] == {}
    assert practice_plan([{"name": "arithmetic", "correct": 1, "total": 2}], 1, 2, 5) == {}
    plan = Curriculum(
        topics=weighted["topic_weights"],
        languages=weighted["language_weights"],
        difficulty=weighted["difficulty_weights"],
        wording="varied",
    )
    assert matches(plan, 12, weighted)
    assert not matches(plan, 13, weighted)
    assert not matches(plan.model_copy(update={"languages": {"en": 1}}), 12, weighted)


@pytest.mark.parametrize(
    "changes",
    [
        {"name": "practice/algebra/hi/advanced"},
        {"name": "arithmetic"},
        {"name": "practice/unknown/hi/expert"},
        {"name": "practice/algebra/hi/secret"},
        {"name": "practice-balanced/motion/hi/expert"},
        {"correct": 12},
        {"correct": 4},
        {"total": 11},
    ],
)
def test_reject_mixed_or_inconsistent_groups(changes):
    items = groups()
    items[1].update(changes)
    with pytest.raises(ValueError):
        practice_plan(items, 15, 30, 10)


def test_practice_is_reproducible_and_training_only():
    from itertools import product

    from foundry.practice import DIMENSIONS

    quotas = {"/".join(cell): 2 for cell in product(*DIMENSIONS)}
    rows = practice_rows(quotas, 123)
    assert rows == practice_rows(dict(reversed(quotas.items())), 123)
    assert Counter("/".join(r["tags"]) for r in rows) == quotas
    assert metrics(rows)["verified"] == metrics(rows)["unique_problems"] == 144
    assert {r["variant"] for r in rows} == {100, 101}
    for row in rows:
        assert partition(row) == "train"
        verified(
            {
                "payload": row,
                "source_refs": [{"engine": "verified.text@1"}],
                "license_policy": {"allowed_training_use": True},
            }
        )
    keys = {prompt_key(row) for row in rows}
    assert not keys.intersection(prompt_key(row) for row in practice_rows(quotas, 123, keys))


def test_student_responses_are_complete_and_aggregated(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from student_loop import request, score, validation

    items = validation(synthetic(300, 42))
    assert items and all(item.split == "validation" for item in items)
    rows = []
    for item in items:
        job = request(item, "student")
        assert len(job["body"]["messages"]) == 2
        assert item.prompt != job["body"]["messages"][1]["content"]
        answer = reference(item.task)
        body = {
            "model": "student",
            "usage": {"prompt_tokens": 32, "completion_tokens": 12, "total_tokens": 44},
            "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": answer}}],
        }
        rows.append({"custom_id": job["custom_id"], "response": {"body": body, "status_code": 200}})
    rows[0]["response"]["body"]["choices"][0]["message"]["content"] = "private text"
    rows[1]["response"]["body"]["choices"][0]["finish_reason"] = "length"

    def run(values):
        path = tmp_path / "results"
        path.write_text("".join(json.dumps(r) + "\n" for r in values))
        return score(items, "student", [path])

    result = run(reversed(rows))
    assert result["correct"] == len(items) - 2
    assert sum(g["total"] for g in result["slices"]) == len(items)
    assert "private text" not in json.dumps(result)
    with pytest.raises(ValueError, match="duplicate"):
        run(rows + [rows[0]])
    with pytest.raises(ValueError, match="Incomplete"):
        run(rows[1:])
    rows[-1]["response"]["body"]["model"] = "different"
    with pytest.raises(ValueError, match="revision"):
        run(rows)


def test_balanced_supplement_excludes_source_and_preserves_parallel_identity(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from student_loop import supplement

    source = list(synthetic(300, 42))
    original = {prompt_key(row) for row, _, _ in source}
    out = tmp_path / "extra"
    result = supplement(source, out, 1, 42, {"seed": 42, "count": 300})
    assert set(result["files"]) == {"train.jsonl", "audit.jsonl", "additional-1.jsonl", "additional-2.jsonl"}
    records = [json.loads(line) for line in (out / "audit.jsonl").read_text().splitlines()]
    keys = [r["problem"] for r in records]
    assert len(set(keys)) == len(keys) == 72
    assert not original.intersection(keys)
    for name in ("train", "additional-1", "additional-2"):
        lines = (out / f"{name}.jsonl").read_text().splitlines()
        assert [prompt_key({"prompt": json.loads(line)["messages"][1]["content"]}) for line in lines] == keys
    with pytest.raises(ValueError):
        supplement(source, out, 14, 42, {})
