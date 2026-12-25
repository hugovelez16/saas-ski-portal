"""Casos de uso de preferencias de avisos del PA (issue #467, seccion 3.3), con repositorio en memoria.

Reglas: #467 seccion 3.3 (lectura sin fila devuelve defaults sin crearla; guardado valida las horas de silencio
antes de tocar la BD con 422; consentimiento igual que SavePushPreferencesUseCase, #99).
"""

import uuid
from datetime import UTC, datetime

import pytest

NOW = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
OLD = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
QUIET_HOURS = {"start": "23:00", "end": "07:00", "timezone": "Europe/Madrid"}


class FakeAdminPreferencesRepository:
    def __init__(self, stored=None):
        self.stored = stored
        self.get_calls: list[str] = []
        self.saved: list = []

    async def get(self, user_id: str):
        self.get_calls.append(user_id)
        return self.stored

    async def save(self, preferences):
        self.saved.append(preferences)
        self.stored = preferences
        return preferences


def _prefs(**overrides):
    from src.push.domain.entities.admin_notification_preferences import AdminNotificationPreferences

    values = {"user_id": str(uuid.uuid4())}
    values.update(overrides)
    return AdminNotificationPreferences(**values)


def _save_use_case(repo):
    from src.push.application.use_cases.save_admin_notification_preferences import (
        SaveAdminNotificationPreferencesUseCase,
    )

    return SaveAdminNotificationPreferencesUseCase(preferences=repo, now=lambda: NOW)


async def _save(repo, user_id: str, *, push_enabled: bool, quiet_hours=None, **flags):
    use_case = _save_use_case(repo)
    values = {
        "push_support_reports": True,
        "push_registrations": True,
        "push_operational_alerts": True,
        "email_support_reports": True,
        "email_operational_alerts": True,
    }
    values.update(flags)
    return await use_case.execute(
        user_id=user_id,
        push_enabled=push_enabled,
        quiet_hours=quiet_hours,
        **values,
    )


# --- Lectura ---


async def test_get_sin_fila_devuelve_los_defaults_sin_crear_fila():
    """#467 seccion 3.3: sin fila, Get devuelve los valores por defecto y no llama a save."""
    from src.push.application.use_cases.get_admin_notification_preferences import (
        GetAdminNotificationPreferencesUseCase,
    )

    repo = FakeAdminPreferencesRepository(stored=None)
    user_id = str(uuid.uuid4())

    result = await GetAdminNotificationPreferencesUseCase(preferences=repo).execute(user_id=user_id)

    assert result.user_id == user_id
    assert result.push_enabled is False
    assert result.push_support_reports is True
    assert result.push_registrations is True
    assert result.push_operational_alerts is True
    assert result.email_support_reports is True
    assert result.email_operational_alerts is True
    assert result.quiet_hours is None
    assert result.consent_at is None
    assert result.consent_revoked_at is None
    assert repo.saved == []


async def test_get_devuelve_la_fila_guardada():
    """#467 seccion 3.3: con fila, Get devuelve los valores guardados."""
    from src.push.application.use_cases.get_admin_notification_preferences import (
        GetAdminNotificationPreferencesUseCase,
    )

    user_id = str(uuid.uuid4())
    stored = _prefs(user_id=user_id, push_enabled=True, push_registrations=False)
    repo = FakeAdminPreferencesRepository(stored=stored)

    result = await GetAdminNotificationPreferencesUseCase(preferences=repo).execute(user_id=user_id)

    assert result is stored
    assert repo.get_calls == [user_id]


# --- Validacion previa a la BD ---


@pytest.mark.parametrize(
    "quiet_hours",
    [
        {"start": "25:00", "end": "07:00", "timezone": "Europe/Madrid"},
        {"start": "23:00", "end": "23:00", "timezone": "Europe/Madrid"},
        {"start": "23:00", "end": "07:00", "timezone": "Mars/Olympus"},
        {"start": "23:00", "end": "07:00"},
        {"start": "23:00", "end": "07:00", "timezone": "Europe/Madrid", "extra": True},
    ],
    ids=["hora-invalida", "inicio-igual-fin", "zona-desconocida", "falta-zona", "clave-extra"],
)
async def test_save_rechaza_horas_de_silencio_invalidas_sin_tocar_el_repositorio(quiet_hours):
    """#467 seccion 3.3: horas de silencio mal formadas -> ValidationDomainException (422) antes de leer o guardar."""
    from src.shared.domain.domain_exceptions import ValidationDomainException

    repo = FakeAdminPreferencesRepository(stored=None)

    with pytest.raises(ValidationDomainException):
        await _save(repo, str(uuid.uuid4()), push_enabled=True, quiet_hours=quiet_hours)

    assert repo.get_calls == []
    assert repo.saved == []


async def test_save_guarda_los_valores_y_devuelve_la_entidad():
    """#467 seccion 3.3: Save persiste los seis booleanos y las horas de silencio validas."""
    repo = FakeAdminPreferencesRepository(stored=None)
    user_id = str(uuid.uuid4())

    result = await _save(
        repo,
        user_id,
        push_enabled=True,
        quiet_hours=QUIET_HOURS,
        push_support_reports=False,
        email_operational_alerts=False,
    )

    assert len(repo.saved) == 1
    assert result.user_id == user_id
    assert result.push_enabled is True
    assert result.push_support_reports is False
    assert result.push_registrations is True
    assert result.push_operational_alerts is True
    assert result.email_support_reports is True
    assert result.email_operational_alerts is False
    assert result.quiet_hours == QUIET_HOURS


# --- Consentimiento ---


async def test_sin_fila_activar_fija_consent_at():
    """#467 seccion 3.3 / #99: sin fila, activar push fija consent_at y deja consent_revoked_at vacio."""
    repo = FakeAdminPreferencesRepository(stored=None)

    result = await _save(repo, str(uuid.uuid4()), push_enabled=True)

    assert result.consent_at == NOW
    assert result.consent_revoked_at is None


async def test_de_apagado_a_encendido_fija_consent_at_y_conserva_consent_revoked_at():
    """#467 seccion 3.3 / #99: apagado -> encendido fija consent_at y conserva consent_revoked_at."""
    user_id = str(uuid.uuid4())
    stored = _prefs(user_id=user_id, push_enabled=False, consent_at=None, consent_revoked_at=OLD)
    repo = FakeAdminPreferencesRepository(stored=stored)

    result = await _save(repo, user_id, push_enabled=True)

    assert result.consent_at == NOW
    assert result.consent_revoked_at == OLD


async def test_de_encendido_a_apagado_fija_consent_revoked_at_y_conserva_consent_at():
    """#467 seccion 3.3 / #99: encendido -> apagado fija consent_revoked_at y conserva consent_at."""
    user_id = str(uuid.uuid4())
    stored = _prefs(user_id=user_id, push_enabled=True, consent_at=OLD, consent_revoked_at=None)
    repo = FakeAdminPreferencesRepository(stored=stored)

    result = await _save(repo, user_id, push_enabled=False)

    assert result.consent_revoked_at == NOW
    assert result.consent_at == OLD


@pytest.mark.parametrize("push_enabled", [True, False], ids=["encendido-sin-cambio", "apagado-sin-cambio"])
async def test_sin_cambio_de_interruptor_conserva_ambas_fechas(push_enabled):
    """#467 seccion 3.3 / #99: sin cambio de push_enabled no se tocan consent_at ni consent_revoked_at."""
    user_id = str(uuid.uuid4())
    stored = _prefs(user_id=user_id, push_enabled=push_enabled, consent_at=OLD, consent_revoked_at=OLD)
    repo = FakeAdminPreferencesRepository(stored=stored)

    result = await _save(repo, user_id, push_enabled=push_enabled)

    assert result.consent_at == OLD
    assert result.consent_revoked_at == OLD
