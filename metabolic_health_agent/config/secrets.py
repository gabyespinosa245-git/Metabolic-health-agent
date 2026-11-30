"""Secure secret management with Google Cloud Secret Manager and env fallback."""

import os
from functools import lru_cache
from .settings import get_settings


@lru_cache(maxsize=32)
def get_secret(secret_name: str, default: str = "") -> str:
    """Retrieve a secret from Google Cloud Secret Manager or environment variables.

    Never hardcodes API keys or credentials. When USE_SECRET_MANAGER is true and
    GCP_PROJECT_ID is configured, fetches the latest version from GCP Secret Manager.
    Otherwise falls back to environment variables.

    Args:
        secret_name: Secret identifier in Secret Manager or env var name.
        default: Default value if the secret is not configured.

    Returns:
        The secret string value, or `default` if unavailable.
    """
    settings = get_settings()
    env_key = secret_name.upper().replace("-", "_")
    env_val = os.getenv(env_key) or os.getenv(secret_name)
    if env_val:
        return env_val

    if settings.use_secret_manager and settings.gcp_project_id:
        try:
            from google.cloud import secretmanager  # type: ignore[import-untyped]

            client = secretmanager.SecretManagerServiceClient()
            resource = (
                f"projects/{settings.gcp_project_id}/secrets/{secret_name}/versions/latest"
            )
            response = client.access_secret_version(request={"name": resource})
            return response.payload.data.decode("utf-8")
        except Exception:
            return default

    return default
