"""Application settings loaded from environment variables with Pydantic."""

from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration for the Metabolic Health ADK Agent."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    google_api_key: str = Field(default="", description="Gemini API key for local runs.")
    google_genai_use_vertexai: bool = Field(default=False)
    gcp_project_id: str = Field(default="")
    gcp_location: str = Field(default="us-central1")
    use_secret_manager: bool = Field(default=False)
    gemini_api_key_secret_name: str = Field(default="gemini-api-key")

    model_fast: str = Field(
        default="gemini-2.5-flash",
        description="Low-latency model for routing, parsing, and formatting.",
    )
    model_reasoning: str = Field(
        default="gemini-2.5-pro",
        description="High-capability model for clinical-nutritional synthesis and planning.",
    )

    database_path: Path = Field(default=Path("./data/metabolic_health.db"))
    private_data_dir: Path = Field(default=Path("./data/private"))
    synthetic_data_dir: Path = Field(default=Path("./data/synthetic"))
    output_dir: Path = Field(default=Path("./output"))
    trace_export_mode: str = Field(default="console", description="console | json | gcp | none")
    log_level: str = Field(default="INFO")
    compaction_max_tokens: int = Field(default=6000)
    compaction_window_turns: int = Field(default=8)


def resolve_data_file(filename: str) -> Path:
    """Return private data file if present locally, otherwise fall back to synthetic data."""
    settings = get_settings()
    private_candidate = Path(settings.private_data_dir) / filename
    if private_candidate.exists():
        return private_candidate
    return Path(settings.synthetic_data_dir) / filename


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
