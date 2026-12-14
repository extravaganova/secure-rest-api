"""Authentication routes and JWT verification."""

from __future__ import annotations

from datetime import datetime, timezone
from functools import wraps
from typing import Any, Callable, TypeVar, cast
from uuid import uuid4

import click
import jwt
from flask import Blueprint, Flask, current_app, g, request
from flask.typing import ResponseReturnValue
from werkzeug.security import check_password_hash, generate_password_hash

from secure_rest_api.extensions import db
from secure_rest_api.models import User

auth_blueprint = Blueprint("auth", __name__, url_prefix="/auth")
RouteFunction = TypeVar("RouteFunction", bound=Callable[..., ResponseReturnValue])
BEARER_SCHEME = "Bearer"


def _create_access_token(user: User) -> str:
    """Create a signed access token for a user."""
    issued_at = datetime.now(timezone.utc)
    expires_at = issued_at + current_app.config["JWT_ACCESS_TOKEN_EXPIRES"]
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "iat": issued_at,
        "exp": expires_at,
        "iss": current_app.config["JWT_ISSUER"],
        "aud": current_app.config["JWT_AUDIENCE"],
        "jti": str(uuid4()),
    }
    return jwt.encode(
        payload,
        current_app.config["JWT_SECRET_KEY"],
        algorithm="HS256",
    )


def login_required(view: RouteFunction) -> RouteFunction:
    """Require a valid bearer token and expose its user through ``flask.g``."""

    @wraps(view)
    def wrapped_view(*args: Any, **kwargs: Any) -> ResponseReturnValue:
        authorization = request.headers.get("Authorization", "")
        scheme, separator, token = authorization.partition(" ")
        if not separator or scheme.lower() != "bearer" or not token:
            return {"error": "Bearer token is required"}, 401

        try:
            payload = jwt.decode(
                token,
                current_app.config["JWT_SECRET_KEY"],
                algorithms=["HS256"],
                audience=current_app.config["JWT_AUDIENCE"],
                issuer=current_app.config["JWT_ISSUER"],
                options={
                    "require": ["sub", "iat", "exp", "iss", "aud", "jti"],
                },
            )
            user_id = int(payload["sub"])
        except (jwt.PyJWTError, KeyError, TypeError, ValueError):
            return {"error": "Token is invalid or expired"}, 401

        user = db.session.get(User, user_id)
        if user is None:
            return {"error": "Token user does not exist"}, 401

        g.current_user = user
        return view(*args, **kwargs)

    return cast(RouteFunction, wrapped_view)


@auth_blueprint.post("/login")
def login() -> ResponseReturnValue:
    """Authenticate a user and return a signed JWT access token."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return {"error": "Request body must be a JSON object"}, 400

    username = payload.get("username")
    password = payload.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return {"error": "Username and password must be strings"}, 400

    user = db.session.execute(
        db.select(User).where(User.username == username),
    ).scalar_one_or_none()
    if user is None or not check_password_hash(user.password_hash, password):
        return {"error": "Invalid username or password"}, 401

    return {
        "access_token": _create_access_token(user),
        "token_type": BEARER_SCHEME,
    }, 200


@click.command("create-user")
@click.argument("username")
@click.option(
    "--password",
    prompt=True,
    hide_input=True,
    confirmation_prompt=True,
)
def create_user_command(username: str, password: str) -> None:
    """Create a local API user with a securely hashed password."""
    normalized_username = username.strip()
    if not normalized_username or len(normalized_username) > 80:
        raise click.ClickException("Username must contain between 1 and 80 characters")
    if len(password) < 12:
        raise click.ClickException("Password must contain at least 12 characters")

    existing_user = db.session.execute(
        db.select(User).where(User.username == normalized_username),
    ).scalar_one_or_none()
    if existing_user is not None:
        raise click.ClickException(f"User {normalized_username!r} already exists")

    user = User(
        username=normalized_username,
        password_hash=generate_password_hash(password, method="scrypt"),
    )
    db.session.add(user)
    db.session.commit()
    click.echo(f"Created user {normalized_username!r}")


def register_auth(app: Flask) -> None:
    """Register authentication routes and CLI commands on an application."""
    app.register_blueprint(auth_blueprint)
    app.cli.add_command(create_user_command)
