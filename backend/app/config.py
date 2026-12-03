from pathlib import Path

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
    sample_data_dir: Path = Path(__file__).resolve().parents[2] / "sampledata"
