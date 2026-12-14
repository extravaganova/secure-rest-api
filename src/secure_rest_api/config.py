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
    JWT_SECRET_KEY = os.getenv(
        "JWT_SECRET_KEY",
        "development-only-secret-change-me",
    )
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=30)
