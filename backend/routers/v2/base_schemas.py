"""Base de los esquemas de v2. Vive aparte para que schemas.py y member_schemas.py no se importen en ciclo."""

from typing import Any

from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, ValidatorFunctionWrapHandler, field_validator

MENSAJE_SURROGATE = "El campo no admite caracteres no válidos"


def contiene_surrogate_suelto(valor: Any) -> bool:
    """Busca surrogates sueltos (#722) en str, y en claves y valores de dict/list anidados.

    Solo los surrogates sueltos fallan al codificar en UTF-8. Usa una pila en lugar de recursion:
    un JSON muy anidado no debe provocar RecursionError.
    """
    pila = [valor]
    while pila:
        actual = pila.pop()
        if isinstance(actual, str):
            try:
                actual.encode("utf-8")
            except UnicodeEncodeError:
                return True
        elif isinstance(actual, dict):
            pila.extend(actual.keys())
            pila.extend(actual.values())
        elif isinstance(actual, list):
            pila.extend(actual)
    return False


def rechazar_surrogates_formulario(campos: dict[str, Any]) -> None:
    """Responde 422 si un campo de formulario (Form) tiene un surrogate suelto (#722).

    Los campos Form no pasan por V2Model. El error no incluye `input`, para no reflejar la contrasena.
    Se llama antes de usar los valores.
    """
    for campo, valor in campos.items():
        if valor is not None and contiene_surrogate_suelto(valor):
            raise RequestValidationError(
                [{"type": "value_error", "loc": ("body", campo), "msg": f"Value error, {MENSAJE_SURROGATE}"}]
            )


class V2Model(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    @field_validator("*", mode="wrap")
    @classmethod
    def _reject_lone_surrogates(cls, value: Any, handler: ValidatorFunctionWrapHandler) -> Any:
        """Rechaza surrogates sueltos en cualquier campo de entrada (#722).

        Primero ejecuta la validacion interna, para que sus errores conserven el loc preciso.
        Despues comprueba la entrada original, no el resultado.
        """
        result = handler(value)
        if contiene_surrogate_suelto(value):
            raise ValueError(MENSAJE_SURROGATE)
        return result
