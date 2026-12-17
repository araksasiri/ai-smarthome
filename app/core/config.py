from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_port: int = 8095
    app_secret_key: str = "dev-only-change-in-production"
    public_base_url: str = ""

    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "home-assets"
    default_household_id: str = ""

    gemini_api_key: str = ""
    ai_vision_model: str = "gemini-3.5-flash-lite"
    ai_deep_vision_model: str = "gemini-3.8-flash"
    ai_image_model: str = "gemini-nano-banana-2.1"
    ai_daily_quota_per_household: int = 50
    ai_makeover_daily_limit: int = 5

    max_upload_bytes: int = 2 * 1024 * 1024  # 2 MB

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
