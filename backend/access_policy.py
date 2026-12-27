"""Politica central de permisos sobre una empresa.

Modulo puro: sin imports de fastapi ni sqlalchemy. Decide a partir de hechos ya
cargados (CompanyFacts); quien lo llama se encarga de leerlos de BD o cache y de
traducir PolicyError a HTTP.
"""

from dataclasses import dataclass

ROLE_PLATFORM_ADMIN = "platform_admin"
ROLE_MANAGER = "manager"
ROLE_WORKER = "worker"

VIEW_AS_ROLES = frozenset({ROLE_WORKER, ROLE_MANAGER})
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
VIEW_AS_WRITE_ALLOWLIST = frozenset({"/v2/auth/switch-scope", "/v2/auth/logout", "/v2/auth/refresh-token"})
IMPERSONATION_WRITE_ALLOWLIST = frozenset(
    {"/v2/auth/switch-scope", "/v2/auth/logout", "/v2/auth/stop-impersonation"}
)
# R-ACC-107: con el cambio de contrasena pendiente solo se admiten estas rutas. No figuran refresh-token,
# logout, verify-2fa ni stop-impersonation porque no pasan por get_verified_user (no se comprueba aqui).
PASSWORD_CHANGE_ALLOWLIST = frozenset(
    {("GET", "/v2/me"), ("POST", "/v2/me/change-password"), ("POST", "/v2/me/password-setup-email")}
)

MSG_NO_ACCESS = "No tienes acceso a esta empresa"
MSG_FORBIDDEN = "No tienes permisos para esta accion"
MSG_SUSPENDED = "Empresa inactiva o suspendida"
MSG_SWITCH_COMPANY = "Cambia a esta empresa para gestionarla"
MSG_MANAGED_READONLY = "En empresas gestionadas solo el equipo gestor puede modificar turnos y tarifas"
MSG_MANAGED_DEFINITIONS_READONLY = "En empresas gestionadas solo el equipo gestor puede modificar los tipos de turno"
MSG_DEFINITIONS_SHARED_COMPANY = "Solo puedes modificar los tipos de turno si eres el unico miembro activo de la empresa"
MSG_CREATE_OWN_COMPANY_FORBIDDEN = "Solo los usuarios normales pueden dar de alta trabajos propios"
MSG_VIEW_AS_READONLY = "Modo 'ver como' de solo lectura: sal del modo para modificar datos"
MSG_IMPERSONATION_READONLY = "Modo suplantacion de solo lectura: sal de la suplantacion para modificar datos"
MSG_PASSWORD_CHANGE_REQUIRED = "Debes cambiar tu contrasena antes de continuar"

_ROLE_RANK = {ROLE_WORKER: 1, ROLE_MANAGER: 2}


class PolicyError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass(frozen=True)
class CompanyFacts:
    company_id: str
    exists: bool
    is_active: bool
    is_managed: bool
    membership_active: bool
    membership_role: str | None  # ya normalizado


def normalize_member_role(role: str | None) -> str | None:
    """El rol `admin` de membresia esta reservado y se trata como manager."""
    if role in ("admin", ROLE_MANAGER):
        return ROLE_MANAGER
    if role == ROLE_WORKER:
        return ROLE_WORKER
    return None


def assert_view_as_read_only(view_as: str | None, method: str, path: str) -> None:
    if view_as and method.upper() not in SAFE_METHODS:
        normalized_path = path.removeprefix("/api") if path.startswith("/api/") else path
        if path not in VIEW_AS_WRITE_ALLOWLIST and normalized_path not in VIEW_AS_WRITE_ALLOWLIST:
            raise PolicyError(403, MSG_VIEW_AS_READONLY)


def assert_impersonation_read_only(token_scope: str | None, method: str, path: str) -> None:
    """En suplantacion solo se admiten metodos seguros o la lista blanca de salida/cambio de empresa (R-ACC-66)."""
    if token_scope == "impersonated" and method.upper() not in SAFE_METHODS:
        normalized_path = path.removeprefix("/api") if path.startswith("/api/") else path
        if path not in IMPERSONATION_WRITE_ALLOWLIST and normalized_path not in IMPERSONATION_WRITE_ALLOWLIST:
            raise PolicyError(403, MSG_IMPERSONATION_READONLY)


def assert_password_change_done(must_change_password: bool, token_scope: str | None, method: str, path: str) -> None:
    """Con el cambio de contrasena pendiente solo se admite la lista blanca; la suplantacion queda exenta (R-ACC-107)."""
    if not must_change_password or token_scope == "impersonated":
        return
    normalized_path = path.removeprefix("/api") if path.startswith("/api/") else path
    if (method.upper(), normalized_path) not in PASSWORD_CHANGE_ALLOWLIST:
        raise PolicyError(403, MSG_PASSWORD_CHANGE_REQUIRED)


def _rank(role: str | None) -> int:
    return _ROLE_RANK.get(role or "", 0)


def authorize_company(
    *,
    is_platform_admin: bool,
    view_as: str | None = None,
    token_company_id: str | None,
    facts: CompanyFacts,
    min_role: str,
) -> str:
    """Devuelve el rol efectivo sobre la empresa o lanza PolicyError.

    La membresia se comprueba ANTES que la suspension para no revelar la
    existencia de empresas suspendidas a quien no es miembro.
    """
    if min_role not in (ROLE_WORKER, ROLE_MANAGER, ROLE_PLATFORM_ADMIN):
        raise ValueError(f"min_role invalido: {min_role}")

    if is_platform_admin:
        if not facts.exists:
            raise PolicyError(404, "Empresa no encontrada")
        if view_as in VIEW_AS_ROLES:
            if min_role == ROLE_PLATFORM_ADMIN or _rank(view_as) < _rank(min_role):
                raise PolicyError(403, MSG_FORBIDDEN)
            if min_role == ROLE_MANAGER and token_company_id != facts.company_id:
                raise PolicyError(403, MSG_SWITCH_COMPANY)
            return view_as
        return ROLE_PLATFORM_ADMIN

    if not facts.exists or not facts.membership_active:
        raise PolicyError(403, MSG_NO_ACCESS)
    if not facts.is_active:
        raise PolicyError(403, MSG_SUSPENDED)
    if min_role == ROLE_PLATFORM_ADMIN:
        raise PolicyError(403, MSG_FORBIDDEN)
    role = normalize_member_role(facts.membership_role)
    if role is None or _rank(role) < _rank(min_role):
        raise PolicyError(403, MSG_FORBIDDEN)
    if min_role == ROLE_MANAGER and token_company_id != facts.company_id:
        raise PolicyError(403, MSG_SWITCH_COMPANY)
    return role


def require_platform_admin(is_platform_admin: bool) -> None:
    if not is_platform_admin:
        raise PolicyError(403, MSG_FORBIDDEN)


def can_write_work_log(*, role: str, is_managed: bool, is_owner: bool) -> None:
    if role in (ROLE_PLATFORM_ADMIN, ROLE_MANAGER):
        return
    if is_managed:
        raise PolicyError(403, MSG_MANAGED_READONLY)
    if not is_owner:
        raise PolicyError(403, MSG_FORBIDDEN)


def can_edit_member_rates(*, role: str, is_managed: bool, is_self: bool) -> None:
    if role in (ROLE_PLATFORM_ADMIN, ROLE_MANAGER):
        return
    if not is_self:
        raise PolicyError(403, MSG_FORBIDDEN)
    if is_managed:
        raise PolicyError(403, MSG_MANAGED_READONLY)


def can_edit_worklog_definitions(*, role: str, is_managed: bool, has_single_active_member: bool) -> None:
    # El worker solo edita los tipos de turno de una empresa autonoma en la que es el unico miembro activo.
    if role in (ROLE_PLATFORM_ADMIN, ROLE_MANAGER):
        return
    if role != ROLE_WORKER:
        raise PolicyError(403, MSG_FORBIDDEN)
    if is_managed:
        raise PolicyError(403, MSG_MANAGED_DEFINITIONS_READONLY)
    if not has_single_active_member:
        raise PolicyError(403, MSG_DEFINITIONS_SHARED_COMPANY)


def can_create_own_company(*, is_platform_admin: bool) -> None:
    # Solo usuarios normales: el PA, el ver como y la suplantacion no dan de alta trabajos propios (#495).
    if is_platform_admin:
        raise PolicyError(403, MSG_CREATE_OWN_COMPANY_FORBIDDEN)


def can_rename_company(*, role: str, is_managed: bool, has_single_active_member: bool) -> None:
    # Solo el PA y el worker unico de una empresa autonoma renombran (#495). El manager no entra.
    if role == ROLE_PLATFORM_ADMIN:
        return
    if role == ROLE_WORKER and not is_managed and has_single_active_member:
        return
    raise PolicyError(403, MSG_FORBIDDEN)


def can_edit_member_settings(*, role: str, is_self: bool) -> None:
    if role in (ROLE_PLATFORM_ADMIN, ROLE_MANAGER):
        return
    if not is_self:
        raise PolicyError(403, MSG_FORBIDDEN)
