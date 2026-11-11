"""Runtime settings read from environment variables set by infra/apps.bicep."""

from __future__ import annotations

import os
import pathlib
from dataclasses import dataclass, field

PACKAGE_ROOT = pathlib.Path(__file__).resolve().parent


def _resolve_assets() -> pathlib.Path:
    """Agent instructions and policy files: /app/assets in the image, the repository's src/ folder locally."""
    configured = os.getenv("TREASURY_ASSETS")
    if configured:
        return pathlib.Path(configured)
    image_path = pathlib.Path("/app/assets")
    if image_path.exists():
        return image_path
    return PACKAGE_ROOT.parents[1]


ASSETS = _resolve_assets()


def _flag(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes")


@dataclass(frozen=True)
class Settings:
    tenant_id: str = field(default_factory=lambda: os.getenv("TENANT_ID", ""))
    api_client_id: str = field(default_factory=lambda: os.getenv("API_CLIENT_ID", ""))
    managed_identity_client_id: str = field(default_factory=lambda: os.getenv("AZURE_CLIENT_ID", ""))
    sql_server: str = field(default_factory=lambda: os.getenv("SQL_SERVER", ""))
    sql_database: str = field(default_factory=lambda: os.getenv("SQL_DATABASE", "sqldb-treasury-ledger"))
    gold_sql_server: str = field(default_factory=lambda: os.getenv("GOLD_SQL_SERVER", ""))
    gold_database: str = field(default_factory=lambda: os.getenv("GOLD_DATABASE", "wh_treasury_gold"))
    servicebus_fqdn: str = field(default_factory=lambda: os.getenv("SERVICEBUS_FQDN", ""))
    audit_blob_endpoint: str = field(default_factory=lambda: os.getenv("AUDIT_BLOB_ENDPOINT", ""))
    control_api_client_id: str = field(default_factory=lambda: os.getenv("CONTROL_API_IDENTITY_CLIENT_ID", ""))
    # The only identity allowed to call the control API with the Treasury.Agent role. Unset means no agent access.
    agent_runner_client_id: str = field(default_factory=lambda: os.getenv("AGENT_RUNNER_CLIENT_ID", ""))
    gateway_url: str = field(default_factory=lambda: os.getenv("AGENT_GATEWAY_URL", ""))
    foundry_project_endpoint: str = field(default_factory=lambda: os.getenv("FOUNDRY_PROJECT_ENDPOINT", ""))
    app_insights_connection_string: str = field(
        default_factory=lambda: os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING", "")
    )
    # Four-eyes: the person who asked the agent to run may not approve its proposal. Production: true.
    require_distinct_approver: bool = field(default_factory=lambda: _flag("REQUIRE_DISTINCT_APPROVER", True))
    # Delegated authority (POL-FUND-001 / POL-FX-003): in-limit Funding and Hedge proposals are auto-approved.
    auto_approve_enabled: bool = field(default_factory=lambda: _flag("AUTO_APPROVE_ENABLED", True))
    auto_approve_funding_limit_sek: float = field(
        default_factory=lambda: float(os.getenv("AUTO_APPROVE_FUNDING_LIMIT_SEK", "50000000")))
    auto_approve_hedge_limit_sek: float = field(
        default_factory=lambda: float(os.getenv("AUTO_APPROVE_HEDGE_LIMIT_SEK", "100000000")))
    # Evaluation gate (RC-AI-01): off, warn (log and record) or enforce (refuse to run an agent that fails). Production: enforce.
    evaluation_gate_mode: str = field(
        default_factory=lambda: os.getenv("EVALUATION_GATE_MODE", "warn").strip().lower())
    max_data_age_hours: int = field(default_factory=lambda: int(os.getenv("MAX_DATA_AGE_HOURS", "36")))
    policy_version: str = field(default_factory=lambda: os.getenv("POLICY_VERSION", "2026.09-draft"))
    # Asynchronous agent runs: how long a completed briefing can be reused, and when a stuck run is failed.
    agent_cache_ttl_minutes: int = field(default_factory=lambda: int(os.getenv("AGENT_CACHE_TTL_MINUTES", "360")))
    agent_run_max_seconds: int = field(default_factory=lambda: int(os.getenv("AGENT_RUN_MAX_SECONDS", "600")))
    # Task 5 execution lane.
    execution_gateway_url: str = field(default_factory=lambda: os.getenv("EXECUTION_GATEWAY_URL", ""))
    execution_api_client_id: str = field(default_factory=lambda: os.getenv("EXECUTION_API_CLIENT_ID", ""))
    runtime_blob_endpoint: str = field(default_factory=lambda: os.getenv("RUNTIME_BLOB_ENDPOINT", ""))
    simulator_container: str = field(default_factory=lambda: os.getenv("SIMULATOR_CONTAINER", "bank-simulator"))
    confirm_delay_seconds: float = field(default_factory=lambda: float(os.getenv("CONFIRM_DELAY_SECONDS", "45")))
    max_recon_attempts: int = field(default_factory=lambda: int(os.getenv("MAX_RECON_ATTEMPTS", "6")))

    def production_violations(self) -> list[str]:
        """Controls that must not be weakened when TREASURY_ENV=production."""
        problems = []
        if not self.require_distinct_approver:
            problems.append("REQUIRE_DISTINCT_APPROVER must be true")
        if self.max_data_age_hours <= 0:
            problems.append("MAX_DATA_AGE_HOURS must be greater than 0")
        if self.evaluation_gate_mode != "enforce":
            problems.append("EVALUATION_GATE_MODE must be enforce")
        return problems

    @property
    def api_scope(self) -> str:
        return f"api://{self.api_client_id}/.default"

    @property
    def execution_scope(self) -> str:
        return f"api://{self.execution_api_client_id}/.default"


def settings() -> Settings:
    current = Settings()
    if os.getenv("TREASURY_ENV", "").strip().lower() == "production":
        problems = current.production_violations()
        if problems:
            raise RuntimeError("Refusing to start with weakened production controls: " + "; ".join(problems))
    return current
