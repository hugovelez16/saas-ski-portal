"""
CRUD Operations Module.

This module contains functions to interact with the database using the SQLAlchemy session.
It abstracts the database queries for creating, reading, updating, and deleting records.
"""

import uuid
from typing import Any

import models
from sqlalchemy import func
from sqlalchemy.orm import Session


def get_user_by_email(db: Session, email: str):  # se retira en #198
    """
    Retrieves a user from the database by their email address.

    Args:
        db (Session): The database session.
        email (str): The email address of the user to retrieve.

    Returns:
        models.User: The user object if found, otherwise None.
    """
    normalized = email.strip().lower()
    return db.query(models.User).filter(func.lower(models.User.email) == normalized).first()


def get_user(db: Session, user_id: str):  # se retira en #198
    return db.query(models.User).filter(models.User.id == user_id).first()


# UserDevice management removed. Sessions are now managed via UserSession in auth.py


def get_company(db: Session, company_id: Any):
    try:
        cid = uuid.UUID(str(company_id)) if not isinstance(company_id, uuid.UUID) else company_id
    except (ValueError, TypeError, AttributeError):
        return None
    return db.query(models.Company).filter(models.Company.id == cid).first()
