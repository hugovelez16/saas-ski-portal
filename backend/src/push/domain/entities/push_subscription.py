"""Suscripcion Web Push tal como la maneja el dominio (ids en texto, fechas con zona UTC)."""

import ipaddress
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlsplit

from urllib3.exceptions import LocationParseError
from urllib3.util import parse_url

from src.shared.domain.domain_exceptions import ValidationDomainException

# Hosts de los servicios push de navegador admitidos. Solo estos pueden recibir el envio.
ALLOWED_PUSH_HOSTS = frozenset(
    {
        "fcm.googleapis.com",
        "updates.push.services.mozilla.com",
        "web.push.apple.com",
    }
)
# Dominios cuyos subdominios tambien se admiten (Apple y Windows reparten el trafico por nodos).
ALLOWED_PUSH_HOST_SUFFIXES = (".push.apple.com", ".notify.windows.com")


@dataclass
class PushSubscription:
    id: str
    user_id: str
    endpoint: str
    p256dh: str
    auth: str
    user_agent: str | None
    created_at: datetime
    disabled_at: datetime | None = None
    last_success_at: datetime | None = None


def validate_push_endpoint(endpoint: str) -> str:
    """Comprueba que el endpoint sea https, con host de servicio push permitido y no una IP.

    Devuelve el endpoint sin cambios. Lanza `ValidationDomainException` si no cumple.
    """
    endpoint = endpoint or ""
    # Espacios, controles y barra invertida hacen que urlsplit y urllib3 lean hosts distintos (SSRF).
    if any(c.isspace() or ord(c) < 32 or c == "\\" for c in endpoint):
        raise ValidationDomainException("El endpoint push contiene caracteres no permitidos")
    try:
        parts = urlsplit(endpoint)
    except ValueError:
        raise ValidationDomainException("El endpoint push no es una URL valida") from None
    if parts.scheme != "https":
        raise ValidationDomainException("El endpoint push debe usar https")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise ValidationDomainException("El endpoint push no puede incluir credenciales")
    try:
        port = parts.port
    except ValueError:
        raise ValidationDomainException("El endpoint push tiene un puerto no valido") from None
    if port not in (None, 443):
        raise ValidationDomainException("El endpoint push solo admite el puerto 443")
    try:
        host = (parts.hostname or "").lower()
        other_host = (parse_url(endpoint).host or "").lower()
    except (ValueError, LocationParseError):
        raise ValidationDomainException("El endpoint push no es una URL valida") from None
    # Etiquetas vacias (host que empieza por "." o contiene "..") no son un host DNS valido.
    if not host or host.startswith(".") or ".." in host:
        raise ValidationDomainException("El endpoint push no tiene host valido")
    if other_host != host:
        raise ValidationDomainException("El endpoint push es ambiguo")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValidationDomainException("El endpoint push no puede apuntar a una IP")
    permitido = host in ALLOWED_PUSH_HOSTS or host.endswith(ALLOWED_PUSH_HOST_SUFFIXES)
    if not permitido:
        raise ValidationDomainException("El host del endpoint push no esta permitido")
    return endpoint
