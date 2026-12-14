"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from datetime import timedelta


class Config:
    """Default runtime configuration."""

    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "sqlite:///secure_rest_api.db",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=30)
    JWT_ISSUER = "secure-rest-api"
    JWT_AUDIENCE = "secure-rest-api-client"
    MAX_CONTENT_LENGTH = 16 * 1024


class ConfigurationError(RuntimeError):
    """Raised when required security configuration is missing or unsafe."""


def validate_security_config(app_config: dict[str, object]) -> None:
    """Reject application startup when the JWT secret is unsafe."""
    secret = app_config.get("JWT_SECRET_KEY")
    if not isinstance(secret, str) or len(secret) < 32:
        raise ConfigurationError(
            "JWT_SECRET_KEY must contain at least 32 characters",
        )
