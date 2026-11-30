"""
Errores del dominio de turnos y calculo de importes (#230).
"""


class MissingRateError(ValueError):
    """El turno no tiene tarifa aplicable (el router lo traduce a 400, R-TUR-14)."""


class UnknownWorkLogTypeError(ValueError):
    """El tipo de turno no existe en worklog_definitions de la empresa (el router lo traduce a 400, R-TUR-13)."""
