from datetime import time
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

    # Path to the Google service account JSON key. Leave unset to disable
    # Google Calendar sync (e.g. in development).
    google_service_account_file: str | None = None

    # Working hours offered to clients. In .env: WORK_DAY_START=09:00,
    # WORK_DAY_END=19:00, WORK_DAYS=[0,1,2,3,4,5]  (0 = Monday ... 6 = Sunday)
    work_day_start: time = time(9, 0)
    work_day_end: time = time(18, 0)
    work_day_weekend_start: time = time(9, 0)
    work_day_weekend_end: time = time(17, 0)
    work_days: list[int] = [0, 1, 2, 3, 4, 5]
    work_day_saturday: int= 5

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
    )


settings = Settings()
