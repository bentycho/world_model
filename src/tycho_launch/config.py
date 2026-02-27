"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env file if present (development convenience)
load_dotenv(Path(__file__).parent.parent.parent / ".env", override=False)


class Settings:
    """Runtime settings resolved from environment variables."""

    @property
    def database_url(self) -> str:
        url = os.getenv("DATABASE_URL", "postgresql://tycho:tycho@localhost:5432/tycho_launch")
        return url

    @property
    def log_level(self) -> str:
        return os.getenv("LOG_LEVEL", "INFO")

    # Convenience alias
    @property
    def DATABASE_URL(self) -> str:  # noqa: N802
        return self.database_url


settings = Settings()
