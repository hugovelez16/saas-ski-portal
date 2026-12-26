"""Aviso de alta publica en los casos de uso de registro y acceso con Google (issue #469, seccion D).

Reutiliza los dobles en memoria de test_register_user_use_case.py. El notificador es un doble que registra las
llamadas y el numero de commits visibles en ese momento.

Reglas: #469 seccion D (notify exactamente 1 vez tras el commit de un alta nueva; 0 si el correo ya existe, si el
alta falla o si Google entra con cuenta existente; un fallo del notificador no impide completar el alta).
"""

from datetime import UTC, datetime

import pytest
from src.access.application.use_cases.auth.google_sign_in import GoogleSignInUseCase
from src.access.application.use_cases.auth.issue_session import IssueAuthSessionUseCase
from src.access.application.use_cases.auth.register_user import RegisterUserUseCase
from src.access.domain.entities.user import User
from src.access.domain.ports.oauth_provider_port import GoogleIdentity
from src.access.domain.ports.public_registration_notifier_port import PublicRegistrationNotifierPort

from tests.access.test_register_user_use_case import (
    _FakeHasher,
    _FakeMailer,
    _FakeRateLimiter,
    _FakeTokenService,
    _InMemoryAuditLog,
    _InMemoryCompanyRepo,
    _InMemoryMemberRepo,
    _InMemorySessionRepo,
    _InMemoryUserRepo,
    _InMemoryVerificationRepo,
    _pw,
)

SUBJECT = "google-sub-469"


class RecordingNotifier(PublicRegistrationNotifierPort):
    """Doble del notificador: cuenta las llamadas y guarda los commits de la sesion en cada una."""

    def __init__(self, verifications: _InMemoryVerificationRepo | None = None, error: Exception | None = None):
        self.calls = 0
        self.commits_at_call: list[int] = []
        self._verifications = verifications
        self._error = error

    async def notify(self) -> None:
        self.calls += 1
        if self._verifications is not None:
            self.commits_at_call.append(self._verifications.commits)
        if self._error is not None:
            raise self._error


def _register_case(*, companies=None, notifier=None, verifications=None, users=None):
    verifications = verifications if verifications is not None else _InMemoryVerificationRepo()
    users = users if users is not None else _InMemoryUserRepo()
    uc = RegisterUserUseCase(
        users,
        companies if companies is not None else _InMemoryCompanyRepo(),
        _InMemoryMemberRepo(),
        verifications,
        _FakeHasher(),
        _FakeMailer(),
        _InMemoryAuditLog(),
        _FakeRateLimiter(),
        registration_notifier=notifier,
    )
    return uc, users


async def _register(uc, email: str = "nueva.persona@vesotel.com"):
    return await uc.execute(email=email, password=_pw(), first_name="Nueva", last_name="Persona")


# --- Registro por correo (RegisterUserUseCase) ---


async def test_alta_nueva_notifica_una_vez_y_despues_del_commit():
    """#469 seccion D: alta nueva -> notify 1 vez, ya con el commit de la sesion hecho."""
    verifications = _InMemoryVerificationRepo()
    notifier = RecordingNotifier(verifications=verifications)
    uc, _ = _register_case(notifier=notifier, verifications=verifications)

    task = await _register(uc)

    assert task is not None
    assert notifier.calls == 1
    assert notifier.commits_at_call == [1]


async def test_correo_existente_no_notifica():
    """#469 seccion D: correo ya registrado -> no hay alta y notify 0 veces."""
    notifier = RecordingNotifier()
    uc, users = _register_case(notifier=notifier)
    users.seed(User(id="existente", email="ya.registrado@vesotel.com", is_active=True))

    result = await _register(uc, email="ya.registrado@vesotel.com")

    assert result is None
    assert notifier.calls == 0


async def test_fallo_de_base_de_datos_revierte_y_no_notifica():
    """#469 seccion D: si el alta falla y se revierte, notify no se llama y el error se propaga."""
    notifier = RecordingNotifier()
    uc, _ = _register_case(companies=_InMemoryCompanyRepo(fail_on_save=True), notifier=notifier)

    with pytest.raises(RuntimeError):
        await _register(uc)

    assert notifier.calls == 0


async def test_fallo_del_notificador_no_impide_completar_el_alta():
    """#469 seccion D: si notify lanza, el alta se completa igual y devuelve la tarea de correo."""
    verifications = _InMemoryVerificationRepo()
    notifier = RecordingNotifier(verifications=verifications, error=RuntimeError("cola caida"))
    uc, _ = _register_case(notifier=notifier, verifications=verifications)

    task = await _register(uc)

    assert task is not None
    assert verifications.commits == 1
    assert verifications.rollbacks == 0
    assert notifier.calls == 1


async def test_sin_notificador_el_alta_sigue_funcionando():
    """#469 seccion D: registration_notifier es opcional; sin el, el alta no cambia."""
    uc, _ = _register_case(notifier=None)

    task = await _register(uc)

    assert task is not None


# --- Acceso con Google (GoogleSignInUseCase) ---


def _google_case(*, companies=None, notifier=None, verifications=None, users=None):
    verifications = verifications if verifications is not None else _InMemoryVerificationRepo()
    users = users if users is not None else _InMemoryUserRepo()
    uc = GoogleSignInUseCase(
        users,
        companies if companies is not None else _InMemoryCompanyRepo(),
        _InMemoryMemberRepo(),
        _InMemoryAuditLog(),
        _FakeHasher(),
        IssueAuthSessionUseCase(_InMemorySessionRepo(), _FakeTokenService()),
        verifications,
        registration_notifier=notifier,
    )
    return uc, users


def _identity(email: str = "google.nuevo@vesotel.com", subject: str = SUBJECT) -> GoogleIdentity:
    return GoogleIdentity(
        subject=subject,
        email=email,
        email_verified=True,
        first_name="Google",
        last_name="Usuario",
    )


async def _sign_in(uc, identity: GoogleIdentity):
    return await uc.execute(identity=identity, device_name=None, ip_address=None)


async def test_google_cuenta_nueva_notifica_una_vez_tras_el_commit():
    """#469 seccion D: alta nueva por Google -> notify 1 vez, con el commit ya hecho."""
    verifications = _InMemoryVerificationRepo()
    notifier = RecordingNotifier(verifications=verifications)
    uc, _ = _google_case(notifier=notifier, verifications=verifications)

    result = await _sign_in(uc, _identity())

    assert result.refresh_token is not None
    assert notifier.calls == 1
    assert notifier.commits_at_call == [1]


async def test_google_cuenta_existente_por_correo_no_notifica():
    """#469 seccion D: entrar con una cuenta ya existente (y solo ligarla) -> notify 0 veces."""
    notifier = RecordingNotifier()
    uc, users = _google_case(notifier=notifier)
    users.seed(
        User(
            id="existente-google",
            email="ana.existente@vesotel.com",
            is_active=True,
            email_verified_at=datetime.now(UTC),
        )
    )

    result = await _sign_in(uc, _identity(email="ana.existente@vesotel.com"))

    assert result.refresh_token is not None
    assert notifier.calls == 0


async def test_google_cuenta_ya_ligada_no_notifica():
    """#469 seccion D: cuenta con el sub de Google ya ligado -> notify 0 veces."""
    notifier = RecordingNotifier()
    uc, users = _google_case(notifier=notifier)
    users.seed(
        User(
            id="ligada",
            email="ligada@vesotel.com",
            is_active=True,
            email_verified_at=datetime.now(UTC),
            google_sub=SUBJECT,
        )
    )

    await _sign_in(uc, _identity(email="ligada@vesotel.com"))

    assert notifier.calls == 0


async def test_google_fallo_de_base_de_datos_no_notifica():
    """#469 seccion D: alta por Google que falla y revierte -> notify 0 veces y el error se propaga."""
    notifier = RecordingNotifier()
    uc, _ = _google_case(companies=_InMemoryCompanyRepo(fail_on_save=True), notifier=notifier)

    with pytest.raises(RuntimeError):
        await _sign_in(uc, _identity(email="google.fallo@vesotel.com"))

    assert notifier.calls == 0


async def test_google_fallo_del_notificador_no_impide_el_acceso():
    """#469 seccion D: si notify lanza, el acceso con Google se completa y devuelve tokens."""
    notifier = RecordingNotifier(error=RuntimeError("cola caida"))
    uc, _ = _google_case(notifier=notifier)

    result = await _sign_in(uc, _identity(email="google.tolerante@vesotel.com"))

    assert result.refresh_token is not None
    assert notifier.calls == 1
