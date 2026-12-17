import json
from decimal import Decimal
from pathlib import Path

import httpx
import pytest


@pytest.fixture
def managed(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import managed_trials

    return managed_trials


def test_rates_and_approval(managed, tmp_path):
    for rate in ["NaN", "Infinity", "-1", "0", "1"]:
        with pytest.raises(ValueError):
            managed.plan("model", 1, rates=[Decimal(rate)] * 2)
    spec = managed.plan("model", 1000000, rates=[Decimal(1)] * 2)
    approval = managed.digest(spec)
    spec["budget_microusd"] += 1
    with pytest.raises(ValueError, match="Approval"):
        managed.submit(None, spec, approval, tmp_path)
    assert not list(tmp_path.iterdir())


def test_inference_receipts(managed, tmp_path):
    def fixture(request):
        assert request.url == "https://api.together.ai/v1/chat/completions"
        assert json.loads(request.content)["max_tokens"] == 16
        return httpx.Response(
            200,
            json={
                "model": "model",
                "choices": [{"message": {"content": "0"}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4},
            },
        )

    spec = managed.plan("model", 1000000, rates=[Decimal(1), Decimal(2)])
    with httpx.Client(base_url=managed.ORIGIN, transport=httpx.MockTransport(fixture)) as client:
        result = managed.submit(client, spec, managed.digest(spec), tmp_path)
        assert result["usage_microusd"] == 54 * 5 < result["reserved_microusd"]
        assert result["scores"]["overall"]["total"] == 54


def test_training_quote_and_replay(managed, tmp_path):
    prices = iter([2, 1, 1])
    calls = []

    def fixture(request):
        if request.url.path.endswith("estimate-price"):
            assert "learning_rate" not in json.loads(request.content)
            return httpx.Response(
                200,
                json={
                    "estimation_available": True,
                    "allowed_to_proceed": True,
                    "estimated_total_price": next(prices),
                },
            )
        if request.method == "GET":
            return httpx.Response(200, json={"id": "ft-1", "status": "running"})
        body = json.loads(request.content)
        assert body == {**spec["training"], **spec["optimizer"]}
        assert body["learning_rate"] == 0.00001 and body["random_seed"] == 42
        calls.append(request.url.path)
        return httpx.Response(200, json={"id": "ft-1"})

    spec = managed.plan("base", 1000000, file_id="file-1")
    approval = managed.digest(spec)
    with httpx.Client(base_url=managed.ORIGIN, transport=httpx.MockTransport(fixture)) as client:
        with pytest.raises(ValueError, match="budget"):
            managed.submit(client, spec, approval, tmp_path)
        assert not list(tmp_path.iterdir())
        assert managed.submit(client, spec, approval, tmp_path)["id"] == "ft-1"
        with pytest.raises(FileExistsError):
            managed.submit(client, spec, approval, tmp_path)
        assert managed.status(client, tmp_path / approval)["status"] == "running"
    assert calls == ["/v1/fine-tunes"]


def test_ambiguous_submission_is_reserved(managed, tmp_path):
    def fixture(request):
        if request.url.path.endswith("estimate-price"):
            return httpx.Response(
                200,
                json={"estimation_available": True, "allowed_to_proceed": True, "estimated_total_price": 1},
            )
        raise httpx.ReadTimeout("timeout")

    spec = managed.plan("base", 1000000, file_id="file-1")
    approval = managed.digest(spec)
    with httpx.Client(base_url=managed.ORIGIN, transport=httpx.MockTransport(fixture)) as client:
        with pytest.raises(httpx.ReadTimeout):
            managed.submit(client, spec, approval, tmp_path)
        with pytest.raises(FileExistsError):
            managed.submit(client, spec, approval, tmp_path)


def test_reconcile_requires_matching_job_and_single_invoice(managed, tmp_path):
    managed.receipt(tmp_path, "job.json", {"id": "ft-5", "reserved_microusd": 180})
    with pytest.raises(ValueError):
        managed.reconcile(tmp_path, "ft-4", 120)
    assert managed.reconcile(tmp_path, "ft-5", 120)["variance_microusd"] == -60
    with pytest.raises(FileExistsError):
        managed.reconcile(tmp_path, "ft-5", 125)
