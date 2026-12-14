"""Protected endpoints for user-owned data."""

from __future__ import annotations

from typing import cast

from flask import Blueprint, g, request
from flask.typing import ResponseReturnValue
from markupsafe import escape

from secure_rest_api.auth import login_required
from secure_rest_api.extensions import db
from secure_rest_api.models import DataItem, User

data_blueprint = Blueprint("data", __name__, url_prefix="/api")


def _serialize_item(item: DataItem) -> dict[str, int | str]:
    """Convert a data item to its JSON response representation."""
    return {
        "id": item.id,
        "title": str(escape(item.title)),
        "content": str(escape(item.content)),
        "created_at": item.created_at.isoformat(),
    }


@data_blueprint.get("/data")
@login_required
def list_data() -> ResponseReturnValue:
    """List data items owned by the authenticated user."""
    current_user = cast(User, g.current_user)
    items = db.session.execute(
        db.select(DataItem)
        .where(DataItem.owner_id == current_user.id)
        .order_by(DataItem.id),
    ).scalars()
    return {"items": [_serialize_item(item) for item in items]}, 200


@data_blueprint.post("/data")
@login_required
def create_data() -> ResponseReturnValue:
    """Create a data item for the authenticated user."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return {"error": "Request body must be a JSON object"}, 400

    title = payload.get("title")
    content = payload.get("content")
    if not isinstance(title, str) or not isinstance(content, str):
        return {"error": "Title and content must be strings"}, 400

    normalized_title = title.strip()
    normalized_content = content.strip()
    if not normalized_title or not normalized_content:
        return {"error": "Title and content must not be empty"}, 400
    if len(normalized_title) > 120 or len(normalized_content) > 1000:
        return {"error": "Title or content exceeds the allowed length"}, 400

    current_user = cast(User, g.current_user)
    item = DataItem(
        title=normalized_title,
        content=normalized_content,
        owner_id=current_user.id,
    )
    db.session.add(item)
    db.session.commit()
    return _serialize_item(item), 201
