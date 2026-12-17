import uuid

import pytest
from conftest import dataset, definition, post, wait


@pytest.mark.integration
@pytest.mark.parametrize("options", [{}, {"wording": "varied"}])
def test_curriculum_publication(owners, options):
    owner = owners[0]
    data, project = dataset(owner, "Verified curriculum")
    recipe = definition(24, uuid.uuid4().int % 1000000)
    recipe["nodes"][0]["config"].update(
        engine="verified.text@1", curriculum={**options, "languages": {"hi": 1, "en": 2}}
    )
    saved = post(owner, "/recipes", {"project_id": project, "definition": recipe})
    run = post(
        owner,
        "/runs",
        {"dataset_id": data["id"], "recipe_revision_id": saved["revision"]["id"], "max_budget_usd": 1},
        expected=202,
    )
    result = wait(owner, run["id"])
    assert result["status"] == "SUCCEEDED", result.get("error")
    report = result["version"]["manifest"]["quality"]["curriculum"]
    assert report["verified"] == 24 and report["languages"] == {"en": 16, "hi": 8}
    assert owners[1].get(f"/v1/datasets/{data['id']}/samples").status_code == 404


@pytest.mark.integration
def test_local_critic_records_evidence(owners):
    owner = owners[0]
    model = owner.get("/v1/providers/catalog").json()["items"][0]
    connection = post(
        owner,
        "/providers",
        {
            "name": "Review test",
            "kind": "local.gguf",
            "model_ref": model["model_ref"],
            "permitted_training_use": True,
            "consent_to_processing": True,
            "terms_version": "Apache-2.0",
            "rights_evidence": "Synthetic test with pinned local weights.",
        },
    )
    data, project = dataset(owner, "Critique evidence")
    recipe = definition(1)
    recipe["nodes"][0].update(
        type="teacher",
        config={
            "connection_id": connection["id"],
            "critic_id": connection["id"],
            "instructions": "Write one short instruction and answer about numbers.",
            "seed": 17,
            "max_output_tokens": 128,
        },
    )
    saved = post(owner, "/recipes", {"project_id": project, "definition": recipe})
    run = post(
        owner,
        "/runs",
        {"dataset_id": data["id"], "recipe_revision_id": saved["revision"]["id"], "max_budget_usd": 1},
        expected=202,
    )
    result = wait(owner, run["id"], timeout=240)
    assert result["status"] == "SUCCEEDED", result.get("error")
    source = result["version"]["manifest"]["source_execution"]
    assert source["critic"]["same_weights"] and source["critic"]["usage"]["completion_tokens"] > 0
    sample = owner.get(f"/v1/datasets/{data['id']}/samples").json()["items"][0]
    assert sample["payload"]["critic_note"] and sample["review_status"] == "UNREVIEWED_MODEL"


@pytest.mark.integration
def test_drop_renderer(owners):
    from test_expansion import build

    owner = owners[0]
    data, _, _, _ = build(
        owner,
        "simulate",
        {
            "object_type": "cylinder",
            "motion": "drop",
            "frames_per_scene": 3,
            "fps": 4,
            "randomize": True,
            "resolution": 64,
            "render_samples": 2,
        },
        count=3,
        modality="image",
    )
    frames = owner.get(f"/v1/datasets/{data['id']}/samples").json()["items"]
    states = [item["payload"]["simulation"]["state"] for item in frames]
    assert len(states) == 3 and max(s["impacts"] for s in states) == 1
    assert all(s["height_m"] >= 0.5 for s in states)


@pytest.mark.integration
def test_embedding_review(tmp_path):
    import hashlib
    import json

    from foundry.diversity import inspect

    path = tmp_path / "questions.jsonl"
    path.write_text(
        "".join(
            json.dumps({"payload": {"prompt": text}, "license_policy": {"allowed_training_use": True}}) + "\n"
            for text in ["What is 3 + 4?", "4+3", "4+3"]
        )
    )
    report = inspect(path, hashlib.sha256(path.read_bytes()).hexdigest(), 0.95, None)
    assert len(report["review_candidates"]) == 2 and all(
        row["normalized_match"] for row in report["review_candidates"]
    )
