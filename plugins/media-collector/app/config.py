from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    redgifs_dir: str = "/vault/redgifs"
    collector_data_dir: str = "/data"
    collector_token: str = ""
    initial_rip_count: int = 5

    @property
    def data_dir(self) -> Path:
        path = Path(self.collector_data_dir).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
