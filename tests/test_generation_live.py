import uuid

import pytest
from conftest import dataset, definition, post, wait


@pytest.mark.integration
def test_curriculum_publication(owners):
    owner = owners[0]
    data, project = dataset(owner, "Verified curriculum")
    recipe = definition(24, uuid.uuid4().int % 1000000)
    recipe["nodes"][0]["config"].update(
        engine="verified.text@1", curriculum={"languages": {"hi": 1, "en": 2}}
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
