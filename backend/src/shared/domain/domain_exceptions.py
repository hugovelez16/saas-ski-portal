"""
Excepciones de dominio para el negocio.
"""


class DomainException(Exception):
    """Excepcion base para todas las anomalias del dominio."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class EntityNotFoundException(DomainException):
    """Lanzada cuando una entidad requerida no existe."""

    pass


class InvalidRateConfigurationException(DomainException):
    """Lanzada cuando la configuracion de tarifa o impuestos es invalida."""

    pass


class UnauthorizedDomainActionException(DomainException):
    """Lanzada cuando una operacion de dominio viola reglas de autorizacion o scope."""

    pass


class InactiveMembershipException(DomainException):
    """Lanzada cuando se intenta operar con una membresia inactiva."""

    pass


class ModuleAccessDeniedException(DomainException):
    """Lanzada cuando no se cuenta con una suscripcion activa para el modulo."""

    pass


class ConflictException(DomainException):
    """Lanzada cuando la operacion choca con el estado actual (p. ej. duplicados o dependencias)."""

    pass


class PlanLimitConfirmationRequired(ConflictException):
    """Sobrecoste de Verde/Azul: hay que confirmar el coste de los adicionales (HTTP 409, issue #280).

    `payload` se expone en la respuesta como `plan_limit`.
    """

    def __init__(self, message: str, *, payload: dict):
        super().__init__(message)
        self.payload = payload


class PlanHardLimitExceeded(ConflictException):
    """Tope duro de plan (p. ej. Pista Roja, 50 monitores) que no admite confirmacion (HTTP 409, issue #280).

    `payload` se expone en la respuesta como `plan_limit`.
    """

    def __init__(self, message: str, *, payload: dict):
        super().__init__(message)
        self.payload = payload


class ValidationDomainException(DomainException):
    """Lanzada cuando los datos de entrada no cumplen las reglas de dominio."""

    pass


class DisposableEmailException(ValidationDomainException):
    """Correo de dominio desechable en registro o reenvio (R-ACC-92). La ruta HTTP lo responde con 422 de validacion."""


class BadRequestException(DomainException):
    """Lanzada ante una peticion incorrecta que no es un fallo de validacion de esquema (HTTP 400)."""

    pass


class EmailDeliveryException(DomainException):
    """Lanzada cuando falla el envio de un correo transaccional (HTTP 500)."""

    pass


class AuthenticationException(DomainException):
    """Lanzada cuando las credenciales o la sesion son invalidas o han caducado (HTTP 401)."""

    def __init__(self, message: str, *, www_authenticate: str | None = None):
        super().__init__(message)
        self.www_authenticate = www_authenticate


class RateLimitExceededException(DomainException):
    """Lanzada cuando se supera un limite de intentos o peticiones (HTTP 429).

    `retry_after` son los segundos hasta que se puede reintentar (cabecera Retry-After), si se conocen.
    """

    def __init__(self, message: str, *, retry_after: int | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class ServiceUnavailableException(DomainException):
    """Lanzada cuando un servicio critico de seguridad no esta disponible (HTTP 503)."""

    pass


class GatewayTimeoutException(DomainException):
    """Lanzada cuando un proveedor externo no responde dentro del tiempo maximo (HTTP 504)."""

    pass
