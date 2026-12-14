"""Flask extension instances shared by application modules."""

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Declarative base for database models."""


db = SQLAlchemy(model_class=Base)
