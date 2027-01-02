from functools import lru_cache
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = Field(default="FunnelHub", validation_alias="APP_NAME")
    app_env: str = Field(default="local", validation_alias="APP_ENV")
    app_debug: bool = Field(default=False, validation_alias="APP_DEBUG")
    database_url: str = Field(
        default="postgresql+asyncpg://funnelhub:funnelhub@localhost:5432/funnelhub",
        validation_alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", validation_alias="REDIS_URL")
    public_base_url: str = Field(
        default="http://localhost:8000", validation_alias="PUBLIC_BASE_URL"
    )
    cors_allowed_origins: list[str] | str = Field(
        default=["http://localhost:5173", "http://127.0.0.1:5173"],
        validation_alias="CORS_ALLOWED_ORIGINS",
    )
    getcourse_webhook_secret: str | None = Field(
        default=None, validation_alias="GETCOURSE_WEBHOOK_SECRET"
    )
    getcourse_webhook_secret_required: bool = Field(
        default=False, validation_alias="GETCOURSE_WEBHOOK_SECRET_REQUIRED"
    )
    getcourse_webhook_rate_limit_per_minute: int = Field(
        default=120, validation_alias="GETCOURSE_WEBHOOK_RATE_LIMIT_PER_MINUTE"
    )
    getcourse_api_base_url: str | None = Field(
        default=None, validation_alias="GETCOURSE_API_BASE_URL"
    )
    getcourse_api_key: str | None = Field(default=None, validation_alias="GETCOURSE_API_KEY")
    getcourse_api_poll_attempts: int = Field(
        default=30, validation_alias="GETCOURSE_API_POLL_ATTEMPTS"
    )
    getcourse_api_poll_interval_seconds: float = Field(
        default=2.0, validation_alias="GETCOURSE_API_POLL_INTERVAL_SECONDS"
    )
    telegram_bot_username: str | None = Field(
        default=None, validation_alias="TELEGRAM_BOT_USERNAME"
    )
    telegram_bot_token: str | None = Field(default=None, validation_alias="TELEGRAM_BOT_TOKEN")
    telegram_api_base_url: str | None = Field(
        default=None, validation_alias="TELEGRAM_API_BASE_URL"
    )
    telegram_proxy_secret: str | None = Field(
        default=None, validation_alias="TELEGRAM_PROXY_SECRET"
    )
    telegram_polling_timeout: int = Field(
        default=30, validation_alias="TELEGRAM_POLLING_TIMEOUT"
    )
    telegram_request_timeout: float = Field(
        default=90.0, validation_alias="TELEGRAM_REQUEST_TIMEOUT"
    )
    most_telegram_bot_username: str | None = Field(
        default=None, validation_alias="MOST_TELEGRAM_BOT_USERNAME"
    )
    most_telegram_bot_token: str | None = Field(
        default=None, validation_alias="MOST_TELEGRAM_BOT_TOKEN"
    )
    vk_group_screen_name: str | None = Field(default=None, validation_alias="VK_GROUP_SCREEN_NAME")
    vk_group_access_token: str | None = Field(
        default=None, validation_alias="VK_GROUP_ACCESS_TOKEN"
    )
    vk_group_id: int | None = Field(default=None, validation_alias="VK_GROUP_ID")
    vk_callback_secret: str | None = Field(default=None, validation_alias="VK_CALLBACK_SECRET")
    vk_confirmation_code: str | None = Field(
        default=None, validation_alias="VK_CONFIRMATION_CODE"
    )
    most_vk_group_screen_name: str | None = Field(
        default=None, validation_alias="MOST_VK_GROUP_SCREEN_NAME"
    )
    most_vk_group_access_token: str | None = Field(
        default=None, validation_alias="MOST_VK_GROUP_ACCESS_TOKEN"
    )
    most_vk_group_id: int | None = Field(default=None, validation_alias="MOST_VK_GROUP_ID")
    most_vk_callback_secret: str | None = Field(
        default=None, validation_alias="MOST_VK_CALLBACK_SECRET"
    )
    most_vk_confirmation_code: str | None = Field(
        default=None, validation_alias="MOST_VK_CONFIRMATION_CODE"
    )
    vk_api_version: str = Field(default="5.199", validation_alias="VK_API_VERSION")
    vk_oauth_client_id: str | None = Field(default=None, validation_alias="VK_OAUTH_CLIENT_ID")
    vk_oauth_client_secret: str | None = Field(
        default=None, validation_alias="VK_OAUTH_CLIENT_SECRET"
    )
    vk_oauth_state_secret: str | None = Field(
        default=None, validation_alias="VK_OAUTH_STATE_SECRET"
    )
    default_funnel_path: str = Field(
        default="content/funnels/aisu_consultation.yml", validation_alias="DEFAULT_FUNNEL_PATH"
    )
    default_email_funnel_path: str | None = Field(
        default="content/funnels/aisu_email.yml",
        validation_alias="DEFAULT_EMAIL_FUNNEL_PATH",
    )
    funnel_runner_interval_seconds: int = Field(
        default=60, validation_alias="FUNNEL_RUNNER_INTERVAL_SECONDS"
    )
    funnel_runner_batch_size: int = Field(default=100, validation_alias="FUNNEL_RUNNER_BATCH_SIZE")
    inbox_admin_username: str | None = Field(
        default=None, validation_alias="INBOX_ADMIN_USERNAME"
    )
    inbox_admin_password_hash: str | None = Field(
        default=None, validation_alias="INBOX_ADMIN_PASSWORD_HASH"
    )
    inbox_session_secret: str | None = Field(
        default=None, validation_alias="INBOX_SESSION_SECRET"
    )
    inbox_session_ttl_seconds: int = Field(
        default=604800, validation_alias="INBOX_SESSION_TTL_SECONDS"
    )
    inbox_login_rate_limit_per_minute: int = Field(
        default=5, validation_alias="INBOX_LOGIN_RATE_LIMIT_PER_MINUTE",
    )
    inbox_app_url: str = Field(
        default="http://127.0.0.1:5173", validation_alias="INBOX_APP_URL"
    )
    inbox_notify_telegram_bot_token: str | None = Field(
        default=None, validation_alias="INBOX_NOTIFY_TELEGRAM_BOT_TOKEN"
    )
    inbox_notify_telegram_chat_id: str | None = Field(
        default=None, validation_alias="INBOX_NOTIFY_TELEGRAM_CHAT_ID"
    )
    inbox_notify_request_timeout: float = Field(
        default=15.0, validation_alias="INBOX_NOTIFY_REQUEST_TIMEOUT"
    )
    email_provider: str = Field(default="disabled", validation_alias="EMAIL_PROVIDER")
    email_from_email: str | None = Field(default=None, validation_alias="EMAIL_FROM_EMAIL")
    email_from_name: str = Field(default="FunnelHub", validation_alias="EMAIL_FROM_NAME")
    email_reply_to_email: str | None = Field(default=None, validation_alias="EMAIL_REPLY_TO_EMAIL")
    email_reply_to_name: str | None = Field(default=None, validation_alias="EMAIL_REPLY_TO_NAME")
    email_default_subject: str = Field(
        default="Сообщение от Aisu Kam", validation_alias="EMAIL_DEFAULT_SUBJECT"
    )
    email_signature_image_url: str | None = Field(
        default=None,
        validation_alias="EMAIL_SIGNATURE_IMAGE_URL",
    )
    email_unisender_go_api_key: str | None = Field(
        default=None,
        validation_alias="EMAIL_UNISENDER_GO_API_KEY",
    )
    email_unisender_go_api_url: str = Field(
        default="https://goapi.unisender.ru/ru/transactional/api/v1/email/send.json",
        validation_alias="EMAIL_UNISENDER_GO_API_URL",
    )
    most_telegram_funnel_path: str = Field(
        default="content/funnels/most_tsennostey.yml",
        validation_alias="MOST_TELEGRAM_FUNNEL_PATH",
    )
    lead_notification_email_to: str | None = Field(
        default=None, validation_alias="LEAD_NOTIFICATION_EMAIL_TO"
    )
    lead_notification_cooldown_seconds: int = Field(
        default=300, validation_alias="LEAD_NOTIFICATION_COOLDOWN_SECONDS"
    )
    most_tsennostey_ingest_token: str | None = Field(
        default=None, validation_alias="MOST_TSENNOSTEY_INGEST_TOKEN"
    )
    aisu_landing_ingest_token: str | None = Field(
        default=None, validation_alias="AISU_LANDING_INGEST_TOKEN"
    )
    aisu_smartcaptcha_server_key: str | None = Field(
        default=None, validation_alias="AISU_SMARTCAPTCHA_SERVER_KEY"
    )
    autopost_upload_dir: str = Field(
        default="/app/uploads/autoposts", validation_alias="AUTOPOST_UPLOAD_DIR"
    )
    autopost_max_image_bytes: int = Field(
        default=10 * 1024 * 1024, validation_alias="AUTOPOST_MAX_IMAGE_BYTES"
    )
    autopost_telegram_chat_id: str | None = Field(
        default=None, validation_alias="AUTOPOST_TELEGRAM_CHAT_ID"
    )
    autopost_vk_owner_id: int | None = Field(default=None, validation_alias="AUTOPOST_VK_OWNER_ID")
    autopost_followup_marker: str | None = Field(
        default="#aisukam", validation_alias="AUTOPOST_FOLLOWUP_MARKER"
    )
    autopost_followup_strip_marker: bool = Field(
        default=True, validation_alias="AUTOPOST_FOLLOWUP_STRIP_MARKER"
    )
    yandex_metrika_token: str | None = Field(
        default=None, validation_alias="YANDEX_METRIKA_TOKEN"
    )
    yandex_metrika_counter_id: str | None = Field(
        default=None, validation_alias="YANDEX_METRIKA_COUNTER_ID"
    )
    google_sheets_leads_webhook_url: str | None = Field(
        default=None, validation_alias="GOOGLE_SHEETS_LEADS_WEBHOOK_URL"
    )
    google_sheets_leads_webhook_secret: str | None = Field(
        default=None, validation_alias="GOOGLE_SHEETS_LEADS_WEBHOOK_SECRET"
    )
    google_sheets_leads_sheet_name: str = Field(
        default="Лиды", validation_alias="GOOGLE_SHEETS_LEADS_SHEET_NAME"
    )
    google_sheets_leads_timeout_seconds: float = Field(
        default=20.0, validation_alias="GOOGLE_SHEETS_LEADS_TIMEOUT_SECONDS"
    )


    @field_validator("autopost_vk_owner_id", mode="before")
    @classmethod
    def normalize_optional_int(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("vk_group_id", "most_vk_group_id", mode="before")
    @classmethod
    def normalize_vk_group_id(cls, value: Any) -> Any:
        if isinstance(value, str):
            clean_value = value.strip()
            if not clean_value:
                return None
            if clean_value.startswith(("public", "club")):
                return clean_value.removeprefix("public").removeprefix("club")
        return value

    @field_validator("cors_allowed_origins")
    @classmethod
    def parse_cors_allowed_origins(cls, value: Any) -> list[str]:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return []
            if value.startswith("[") and value.endswith("]"):
                import json

                try:
                    parsed = json.loads(value)
                    if isinstance(parsed, list):
                        return [str(item).strip() for item in parsed if str(item).strip()]
                except Exception:
                    pass
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        if isinstance(value, (list, tuple, set)):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        return ["http://localhost:5173", "http://127.0.0.1:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
