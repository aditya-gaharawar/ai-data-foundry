import pytest
from foundry.config import settings


@pytest.mark.parametrize(
    "changes",
    [
        {"auth_mode": "local"},
        {"dev_password": "development"},
        {"allowed_origins": "http://example.org"},
        {"allowed_origins": "https://*.example.org"},
        {"database_url": "postgresql+psycopg://db/foundry"},
        {"s3_endpoint": "http://storage"},
        {"allow_external_provider_calls": True},
    ],
)
def test_production_requires_private_configuration(changes):
    config = settings().model_copy(
        update={
            "app_env": "production",
            "auth_mode": "password",
            "dev_password": "",
            "allowed_origins": "https://app.example.org",
            "database_url": "postgresql+psycopg://db/foundry?sslmode=verify-full",
            "temporal_address": "workflow.example.org:7233",
            "s3_endpoint": "https://storage.example.org",
            "s3_public_endpoint": "https://storage.example.org",
        }
    )
    config.validate_runtime()
    with pytest.raises(RuntimeError):
        config.model_copy(update=changes).validate_runtime()
