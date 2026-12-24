"""Application settings, read from environment variables (and .env in development)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "OpalPOS API"
    app_env: Literal["local", "test", "staging", "production"] = "local"
    debug: bool = False

    database_url: str = "postgresql+asyncpg://opalpos:opalpos@localhost:5432/opalpos"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    # A page sends several requests at once, all with the same refresh token. For this long after it was
    # replaced, the old token still gets the session that replaced it, so nobody is logged out by a race.
    refresh_grace_seconds: int = 30
    # An admin is signed out after this long without doing anything: working renews the token, but never
    # past admin_session_hours after the log-in.
    admin_token_minutes: int = 120
    admin_session_hours: int = 12
    # A new shop can't be used until a super admin approves it; its free trial starts then.
    new_shops_need_approval: bool = True
    # "Open as owner": how long the SaaS admin's shop session lasts (no refresh), and how long
    # rows the admin creates inside the shop are kept before the clean-up job deletes them.
    impersonation_minutes: int = 30
    # The same in setup mode (filling a new client's shop; what is added stays).
    setup_session_minutes: int = 120
    admin_temp_data_hours: int = 2

    # The nightly server backups (infra/backup.sh), mounted read-only, for Admin → Backups.
    backup_dir: str = "/backups"
    backup_keep_days: int = 14
    # Alert checks (worker, every 5 minutes): the API's health address from inside the server.
    # Empty: not checked (local / tests). The web app is checked at app_url.
    api_check_url: str = ""

    # Email (password reset codes). Empty smtp_host: emails are only logged (local / test).
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "OpalPOS <no-reply@opalpos.local>"

    # SMS (Twilio) for alerts. Empty: SMS is only logged. The from number, or a Messaging Service
    # SID (MG...), must be one the Twilio account owns.
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    sms_from: str = ""
    smtp_starttls: bool = True
    password_reset_minutes: int = 15

    # Free trial for new sign-ups: how long, and which plan's limits apply meanwhile.
    trial_days: int = 14
    trial_plan_code: str = "growth"

    # Shop web addresses: <slug>.<store_domain> (e.g. opalpossystems.com). Empty: no store addresses.
    # store_url_format overrides the link shown to people, e.g. "http://{slug}.localhost:3000" locally.
    store_domain: str = ""
    store_url_format: str = ""
    # The app's own address (the server's .env already has APP_DOMAIN for Caddy), for links in emails.
    app_domain: str = ""
    # Days a "set your password" link (shops added by a SaaS admin) keeps working.
    invite_days: int = 3

    @property
    def app_url(self) -> str:
        return f"https://{self.app_domain}" if self.app_domain else "http://localhost:3000"

    cors_origins: list[str] = ["http://localhost:3000"]
    sentry_dsn: str | None = None

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
