from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).parents[2] / ".env", extra="ignore", hide_input_in_errors=True
    )

    public_url: str = "http://localhost:5174"
    db_host: str = "127.0.0.1"
    db_port: int = 5433
    db_name: str = "zuri"
    db_owner_password: str = ""  # only migrations need it; the running API is not given it
    db_app_password: str = Field(min_length=16)
    session_secret: str = Field(min_length=32)
    google_client_id: str = ""
    google_client_secret: str = ""
    dev_sign_in: bool = False

    livekit_url: str = ""
    livekit_api_key: str = ""
    livekit_api_secret: str = ""
    # Only the voice agent uses these
    speech_provider: Literal["smallest", "sarvam"] = "smallest"
    smallest_api_key: str = ""
    sarvam_api_key: str = ""
    anthropic_api_key: str = ""
    model: str = "claude-haiku-5-5"

    max_call_seconds: int = 300
    max_calls_per_day: int = 20  # for each customer
    max_calls_per_day_total: int = 60  # for all of Zuri, demos included
    demo_call_seconds: int = 120
    demo_calls_per_visitor: int = 3  # a day
    demo_calls_per_day: int = 15  # for all demos together

    @model_validator(mode="after")
    def check(self):
        self.public_url = self.public_url.rstrip("/")
        if self.dev_sign_in and urlsplit(self.public_url).hostname not in ("localhost", "127.0.0.1"):
            raise ValueError("DEV_SIGN_IN lets anyone in, so it only works when PUBLIC_URL is on localhost")
        return self

    @property
    def secure(self) -> bool:
        return self.public_url.startswith("https://")

    @property
    def worker_name(self) -> str:
        # The laptop and the server share a LiveKit project. Different names keep their calls apart.
        return "zuri" if self.secure else "zuri-dev"

    def database_url(self, role: str) -> URL:
        password = {"zuri_owner": self.db_owner_password, "zuri_app": self.db_app_password}[role]
        return URL.create("postgresql+asyncpg", role, password, self.db_host, self.db_port, self.db_name)


settings = Settings()
