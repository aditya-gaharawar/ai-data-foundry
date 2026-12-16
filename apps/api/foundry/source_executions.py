"""Durable accepted source artifacts for real model and renderer executions."""

import json

from sqlalchemy import select

from .db import Session, uid
from .errors import Problem
from .models import ProviderConnection, Run, RunEvent, Usage
from .providers import ImageGenerateConfig, TeacherConfig, infer_local, require_provider
from .references import reference_guard
from .security import canonical, digest
from .simulations import SimulationConfig, rendered_scene
from .storage import put_immutable, read_artifact


def prepare_source(run_id, organization_id, node, heartbeat):
    with Session() as db:
        run = db.scalar(select(Run).where(Run.id == run_id, Run.organization_id == organization_id))
        if run.checkpoint.get("source_artifact"):
            return json.loads(read_artifact(run.checkpoint["source_artifact"]))

    def cancelled():
        with Session() as db:
            run = db.scalar(select(Run).where(Run.id == run_id, Run.organization_id == organization_id))
            if run.cancel_requested or run.status in {"FAILED", "CANCELLED"}:
                return True
            if node["type"] in {"teacher", "image_generate"}:
                provider = db.scalar(
                    select(ProviderConnection).where(
                        ProviderConnection.id == node["config"]["connection_id"],
                        ProviderConnection.organization_id == organization_id,
                    )
                )
                if critic_id := node["config"].get("critic_id"):
                    critic = db.scalar(
                        select(ProviderConnection).where(
                            ProviderConnection.id == critic_id,
                            ProviderConnection.organization_id == organization_id,
                        )
                    )
                    if not critic or critic.revoked:
                        raise Problem(403, "PROVIDER_REVOKED", "The critic was revoked.")
                if not provider or provider.revoked:
                    raise Problem(
                        403, "PROVIDER_REVOKED", "The provider connection was revoked during execution."
                    )
            return False

    if node["type"] in {"teacher", "image_generate"}:
        config = (
            (TeacherConfig if node["type"] == "teacher" else ImageGenerateConfig)
            .model_validate(node["config"])
            .model_dump()
        )
        with Session() as db:
            provider = db.scalar(
                select(ProviderConnection).where(
                    ProviderConnection.id == config["connection_id"],
                    ProviderConnection.organization_id == organization_id,
                )
            )
            if not provider:
                raise Problem(404, "NOT_FOUND", "Provider connection not found.")
            require_provider(provider, "structured_text" if node["type"] == "teacher" else "image")
            rights, provider_id = provider.rights, provider.id
            teacher_ref = provider.model_ref
            critic_ref = None
            if critic_id := config.get("critic_id"):
                critic = db.scalar(
                    select(ProviderConnection).where(
                        ProviderConnection.id == critic_id,
                        ProviderConnection.organization_id == organization_id,
                    )
                )
                if not critic:
                    raise Problem(404, "NOT_FOUND", "Critic not found.")
                require_provider(critic, "structured_text")
                critic_ref = critic.model_ref
                critic_rights = critic.rights
        result = infer_local(config, heartbeat, cancelled, organization_id, teacher_ref)
        review_info = None
        if critic_ref:
            review = infer_local(
                {**config, "review": result["samples"], "temperature": 0.0},
                heartbeat,
                cancelled,
                organization_id,
                critic_ref,
            )
            for sample, comment in zip(result["samples"], review["reviews"], strict=True):
                sample["critic_note"] = comment
            for metric, quantity in review["usage"].items():
                result["usage"][metric] += quantity
            result["duration_ms"] += review["duration_ms"]
            review_info = {
                "model": review["model"],
                "connection_id": critic_id,
                "rights": critic_rights,
                "usage": review["usage"],
                "same_weights": review["model"]["sha256"] == result["model"]["sha256"],
            }
        prepared = {
            "samples": [
                {"payload": sample, "review_status": "UNREVIEWED_MODEL"} for sample in result["samples"]
            ],
            "metadata": {
                "engine": "local.llama.cpp@0.3.19",
                "connection_id": provider_id,
                "model": result["model"],
                "rights": rights,
                "critic": review_info,
                "usage": result["usage"],
                "duration_ms": result["duration_ms"],
                "worker_reused": result["worker_reused"],
                "instructions_sha256": digest(config["instructions"]),
                "verification": "JSON schema only; not factual accuracy",
                "external_cost_usd": 0,
            },
        }
    else:
        config = SimulationConfig.model_validate(node["config"]).model_dump()
        with rendered_scene(config, organization_id, heartbeat, cancelled) as prepared:
            return _accept_source(run_id, organization_id, prepared)
    with reference_guard(organization_id):
        heartbeat()
        if cancelled():
            raise Problem(409, "CANCELLED", "Inference cancelled before artifact attachment.")
        return _accept_source(run_id, organization_id, prepared)


def _accept_source(run_id, organization_id, prepared):
    artifact = put_immutable(organization_id, canonical(prepared), "application/json")
    with Session.begin() as db:
        run = db.scalar(
            select(Run).where(Run.id == run_id, Run.organization_id == organization_id).with_for_update()
        )
        if run.cancel_requested or run.status in {"FAILED", "CANCELLED", "SUCCEEDED"}:
            raise Problem(409, "CANCELLED", "Source completion was cancelled before acceptance.")
        if run.checkpoint.get("source_artifact"):
            return json.loads(read_artifact(run.checkpoint["source_artifact"]))
        run.checkpoint = {
            **run.checkpoint,
            "source_artifact": artifact,
            "source_metadata": prepared["metadata"],
        }
        db.add(
            RunEvent(
                id=uid("log"),
                organization_id=organization_id,
                run_id=run_id,
                event_type="source.accepted",
                message="Real source output persisted with engine provenance and checksums.",
                data={"artifact_sha256": artifact["sha256"], "engine": prepared["metadata"]["engine"]},
            )
        )
        for metric, quantity in prepared["metadata"].get("usage", {}).items():
            db.add(
                Usage(
                    id=uid("use"),
                    organization_id=organization_id,
                    run_id=run_id,
                    metric="provider_accepted_" + metric,
                    quantity=quantity,
                    dedupe_key="accepted-source",
                )
            )
        db.add(
            Usage(
                id=uid("use"),
                organization_id=organization_id,
                run_id=run_id,
                metric="source_execution_ms",
                quantity=prepared["metadata"]["duration_ms"],
                dedupe_key="accepted-source",
            )
        )
    return prepared
