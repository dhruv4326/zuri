from pathlib import Path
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

    @model_validator(mode="after")
    def check(self):
        self.public_url = self.public_url.rstrip("/")
        if self.dev_sign_in and urlsplit(self.public_url).hostname not in ("localhost", "127.0.0.1"):
            raise ValueError("DEV_SIGN_IN lets anyone in, so it only works when PUBLIC_URL is on localhost")
        return self

    @property
    def secure(self) -> bool:
        return self.public_url.startswith("https://")

    def database_url(self, role: str) -> URL:
        password = {"zuri_owner": self.db_owner_password, "zuri_app": self.db_app_password}[role]
        return URL.create("postgresql+asyncpg", role, password, self.db_host, self.db_port, self.db_name)


settings = Settings()
