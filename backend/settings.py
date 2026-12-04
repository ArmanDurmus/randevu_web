from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent

class Settings(BaseSettings):
    turkeysms_api_key: str
    turkeysms_sender: str
    database_url: str

    # Generate one with: python -c "import secrets; print(secrets.token_urlsafe(64))"
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # Public URL of the frontend, used to build the cancel link sent by SMS,
    # e.g. https://randevu.example.com  (no trailing slash)
    frontend_base_url: str

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
    )


settings = Settings()
