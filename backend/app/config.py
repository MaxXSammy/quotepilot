from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Read from environment variables with the prefix ``QP_``."""

    model_config = SettingsConfigDict(env_prefix="QP_")

    database_url: str = "sqlite:///data/quotepilot.db"
    # Enables password-less one-click logins. Never enable it with real data.
    demo_mode: bool = False
    cookie_secure: bool = True
    session_hours: int = 8
    login_attempts_per_account: int = 5
    login_attempts_per_ip: int = 20
    login_window_seconds: int = 900
    static_dir: Path | None = None
    # Parse documents in a child process with a time limit. Tests may switch it off.
    isolate_parser: bool = True
    # "ollama" reads new quotes with a local model instead of the rules.
    extraction_mode: Literal["offline", "ollama"] = "offline"
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.1:latest"
    ollama_timeout_seconds: int = 180
    sample_data_dir: Path = Path(__file__).resolve().parents[2] / "sampledata"

    @field_validator("ollama_url")
    @classmethod
    def only_this_machine(cls, url: str) -> str:
        """Quote documents are sent there, so nothing but a local address is accepted."""
        parts = urlsplit(url)
        local = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}
        if parts.scheme != "http" or parts.hostname not in local or parts.username:
            raise ValueError("ollama_url must be a local http address")
        return url
