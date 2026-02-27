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

    @property
    def anthropic_api_key(self) -> str | None:
        """Anthropic API key for Claude-based extraction. Required for extract commands."""
        return os.getenv("ANTHROPIC_API_KEY")

    @property
    def ncbi_api_key(self) -> str | None:
        """NCBI E-utilities API key (optional). Raises rate limit from 3 to 10 req/s."""
        return os.getenv("NCBI_API_KEY")

    @property
    def extraction_model(self) -> str:
        """Claude model to use for publication extraction."""
        return os.getenv("EXTRACTION_MODEL", "claude-haiku-4-5-20251001")

    # Convenience aliases
    @property
    def DATABASE_URL(self) -> str:  # noqa: N802
        return self.database_url


settings = Settings()
