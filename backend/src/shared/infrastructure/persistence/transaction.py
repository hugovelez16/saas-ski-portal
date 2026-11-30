"""Utilidades de transaccion compartidas por los repositorios SQLAlchemy."""

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


def commit_or_rollback(db: Session, *, commit: bool = True) -> None:
    """Confirma la transaccion (o solo hace flush si `commit` es False); ante error de SQLAlchemy la revierte
    para no dejar la sesion rota y relanza la excepcion.
    """
    try:
        if commit:
            db.commit()
        else:
            db.flush()
    except SQLAlchemyError:
        db.rollback()
        raise
