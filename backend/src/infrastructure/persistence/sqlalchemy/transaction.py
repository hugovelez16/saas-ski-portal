"""Utilidades de transaccion compartidas por los repositorios SQLAlchemy."""

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


def commit_or_rollback(db: Session) -> None:
    """Confirma la transaccion; ante error de SQLAlchemy la revierte para no dejar la sesion rota."""
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise
