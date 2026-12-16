import uuid

import pytest
from conftest import pipeline, post, wait


@pytest.mark.integration
def test_replayed_run_preserves_version_and_sample_pages(owners):
    owner, other = owners
    dataset, recipe = pipeline(owner, count=101)
    dataset_id = dataset["id"]
    key = uuid.uuid4().hex
    body = {"dataset_id": dataset_id, "recipe_revision_id": recipe["revision"]["id"], "max_budget_usd": 1}
    run = post(owner, "/runs", body, key=key, expected=202)
    result = wait(owner, run["id"])
    assert result["status"] == "SUCCEEDED", result.get("error")
    assert post(owner, "/runs", body, key=key, expected=202)["id"] == run["id"]
    root = f"/v1/datasets/{dataset_id}"
    versions = owner.get(f"{root}/versions").raise_for_status().json()["items"]
    assert [item["id"] for item in versions] == [result["version"]["id"]]
    params = {"version_id": versions[0]["id"], "limit": 100}
    first = owner.get(f"{root}/samples", params=params).raise_for_status().json()
    assert first["next_offset"] == 100
    params["offset"] = first["next_offset"]
    last = owner.get(f"{root}/samples", params=params).raise_for_status().json()
    assert last["next_offset"] is None
    rows = first["items"] + last["items"]
    assert len(rows) == len({row["sample_id"] for row in rows}) == 101
    assert all(row["generation_run_id"] == run["id"] for row in rows)
    assert other.get(f"{root}/samples", params=params).status_code == 404
