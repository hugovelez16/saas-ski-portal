"""Dependencias propias del asistente de ayuda de la API v2 (#621)."""

import auth
from database import get_db
from fastapi import Depends

from routers import deps as routers_deps


def get_active_company_is_managed(current_user=Depends(auth.get_verified_user), db=Depends(get_db)) -> bool | None:
    """Modo de la empresa activa de la sesion; None si no hay rol ni empresa activa."""
    if not (getattr(current_user, "active_role", None) and getattr(current_user, "active_company_id", None)):
        return None
    return routers_deps.load_company_facts(db, current_user, current_user.active_company_id).is_managed
