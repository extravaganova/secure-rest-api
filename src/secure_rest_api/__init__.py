"""Application factory for the secure REST API."""

from __future__ import annotations

from flask import Flask, Response
from werkzeug.exceptions import RequestEntityTooLarge

from secure_rest_api.auth import register_auth
from secure_rest_api.config import Config, validate_security_config
from secure_rest_api.data import data_blueprint
from secure_rest_api.extensions import db
from secure_rest_api.models import DataItem, User

__all__ = ["create_app"]

_MODELS = (DataItem, User)


def create_app(config: type[Config] = Config) -> Flask:
    """Create and configure a Flask application instance."""
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config)
    validate_security_config(app.config)

    db.init_app(app)
    register_auth(app)
    app.register_blueprint(data_blueprint)

    @app.after_request
    def add_security_headers(response: Response) -> Response:
        """Apply restrictive headers suitable for a JSON-only API."""
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; frame-ancestors 'none'"
        )
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.errorhandler(RequestEntityTooLarge)
    def request_too_large(_error: RequestEntityTooLarge) -> tuple[dict[str, str], int]:
        """Return JSON when a request exceeds the configured size limit."""
        return {"error": "Request body is too large"}, 413

    with app.app_context():
        # Referencing the models makes their registration explicit before table creation.
        _ = _MODELS
        db.create_all()

    @app.get("/health")
    def health() -> tuple[dict[str, str], int]:
        """Return a lightweight application health response."""
        return {"status": "ok"}, 200

    return app
