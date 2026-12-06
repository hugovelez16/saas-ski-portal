"""Claims del JWT de acceso ya decodificados (usados por auth.py al resolver la peticion)."""

from pydantic import BaseModel, EmailStr


class TokenData(BaseModel):
    """Claims del JWT de acceso ya decodificados.

    `user_id` es el sub del token, `company_id` el claim `cid` (empresa activa), `scope` el alcance
    y `admin_user_id` el administrador que actua en nombre del usuario, si lo hay.
    """

    user_id: str | None = None
    company_id: str | None = None
    scope: str = "full"
    email: EmailStr | None = None
    admin_user_id: str | None = None
    exp: float | int | None = None
