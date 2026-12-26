"""Adaptador `PushPublicRegistrationNotifier` (issue #469, seccion D) con dobles en memoria.

Reglas: #469 seccion D (notify ejecuta el caso de uso de push una vez; ante excepcion hace rollback de la sesion y
no propaga, para que el alta o el acceso ya confirmados se completen igual).
"""

from src.access.infrastructure.public_registration_notifier import PushPublicRegistrationNotifier


class FakeDb:
    def __init__(self):
        self.rollbacks = 0

    def rollback(self) -> None:
        self.rollbacks += 1


class FakeNotifyUseCase:
    def __init__(self, error: Exception | None = None):
        self.calls = 0
        self._error = error

    async def execute(self) -> None:
        self.calls += 1
        if self._error is not None:
            raise self._error


async def test_notify_ejecuta_el_caso_de_uso_una_vez_sin_rollback():
    """#469 seccion D: camino feliz -> un unico execute del caso de uso y ningun rollback."""
    db = FakeDb()
    use_case = FakeNotifyUseCase()

    await PushPublicRegistrationNotifier(db, use_case).notify()

    assert use_case.calls == 1
    assert db.rollbacks == 0


async def test_notify_con_excepcion_hace_rollback_y_no_propaga():
    """#469 seccion D: si el caso de uso lanza, se hace rollback de la sesion y notify no propaga."""
    db = FakeDb()
    use_case = FakeNotifyUseCase(error=RuntimeError("fallo de push"))

    await PushPublicRegistrationNotifier(db, use_case).notify()

    assert use_case.calls == 1
    assert db.rollbacks == 1
