from functools import lru_cache
from urllib.parse import parse_qs, urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: str = "local"
    auth_mode: str = "local"
    app_secret: str
    database_url: str
    s3_endpoint: str = "http://localhost:9000"
    s3_public_endpoint: str = "http://localhost:9000"
    s3_access_key: str
    s3_secret_key: str
    s3_bucket: str = "foundry"
    s3_restore_map_file: str | None = None
    temporal_address: str = "localhost:7233"
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    dev_password: str = ""
    local_rate_micro_usd: int = 1000
    webhook_local_hosts: str = "localhost,127.0.0.1,webhook-receiver"
    local_webhook_url: str = "http://localhost:9100/events"
    max_upload_bytes: int = 20 * 1024 * 1024
    local_model_manifest: str = ".local/models/manifest.json"
    blender_executable: str = "/usr/bin/blender"
    blender_version: str = "4.3.2"
    provider_http_allowlist: str = ""
    allow_external_provider_calls: bool = False

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",")]

    @property
    def local(self) -> bool:
        return self.app_env == "local"

    def validate_runtime(self) -> None:
        if len(self.app_secret) < 32 or self.app_secret == "generated-by-bootstrap":
            raise RuntimeError("Supply a private APP_SECRET of at least 32 characters.")
        if self.local:
            if self.auth_mode != "local" or self.dev_password in {"", "generated-by-bootstrap"}:
                raise RuntimeError("Run make bootstrap and use local authentication for development.")
            return
        if self.app_env not in {"staging", "production"} or self.auth_mode != "password":
            raise RuntimeError("Select staging or production with managed password accounts.")
        if self.dev_password or self.allow_external_provider_calls:
            raise RuntimeError("Development credentials and external provider calls must be disabled.")
        for origin in self.origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
                or "*" in origin
            ):
                raise RuntimeError("ALLOWED_ORIGINS requires explicit HTTPS origins.")
        for endpoint in (self.s3_endpoint, self.s3_public_endpoint):
            parsed = urlsplit(endpoint)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None:
                raise RuntimeError("Configure HTTPS object storage endpoints.")
        database = urlsplit(self.database_url)
        if parse_qs(database.query).get("sslmode") != ["verify-full"]:
            raise RuntimeError("Require verified PostgreSQL TLS.")
        if not self.s3_access_key or self.s3_secret_key in {"", "generated-by-bootstrap"}:
            raise RuntimeError("Configure private storage credentials.")
        if self.temporal_address.startswith(("localhost", "127.0.0.1")):
            raise RuntimeError("Provide a dedicated TLS Temporal endpoint.")


@lru_cache
def settings() -> Settings:
    config = Settings()
    config.validate_runtime()
    return config
