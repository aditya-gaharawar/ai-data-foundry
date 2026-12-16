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
        assert len(keys) == 1
    assert prompt_key({"prompt": "What is 12 × 5?"}) == prompt_key(
        {"prompt": "The product of 5 and 12", "response": "wrong"}
    )
    assert prompt_key({"prompt": "Example 3: What is 4 + 8?"}) == prompt_key({"prompt": "8+4"})
    assert prompt_key({"prompt": "3+4"}) != prompt_key({"prompt": "3×4"})
