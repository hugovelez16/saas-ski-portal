"""Caso de uso CreateSupportReportUseCase con dobles en memoria (issue #59).

Los puertos (repositorio, notificador, rate limiter) se sustituyen por implementaciones en memoria:
no hay BD, ni SMTP, ni Redis en estas pruebas.
"""

import uuid
from datetime import datetime

import pytest
from src.shared.domain.domain_exceptions import RateLimitExceededException, ValidationDomainException
from src.support.application.use_cases.create_support_report import CreateSupportReportUseCase
from src.support.domain.entities.support_report import SupportReport
from src.support.domain.ports.support_notifier_port import SupportNotifierPort
from src.support.domain.ports.support_rate_limiter_port import SupportRateLimiterPort
from src.support.domain.ports.support_report_repository_port import SupportReportRepositoryPort


class InMemorySupportRepository(SupportReportRepositoryPort):
    def __init__(self):
        self.saved: list[SupportReport] = []

    async def add(self, report: SupportReport) -> SupportReport:
        self.saved.append(report)
        return report


class RecordingNotifier(SupportNotifierPort):
    def __init__(self, error: Exception | None = None):
        self.calls: list[tuple[SupportReport, str]] = []
        self.error = error

    async def notify(self, report: SupportReport, reporter_email: str) -> None:
        self.calls.append((report, reporter_email))
        if self.error is not None:
            raise self.error


class StubRateLimiter(SupportRateLimiterPort):
    def __init__(self, allowed: bool = True):
        self.allowed = allowed
        self.calls: list[str] = []

    async def allow(self, user_id: str) -> bool:
        self.calls.append(user_id)
        return self.allowed


def _payload(**overrides):
    data = {
        "user_id": str(uuid.uuid4()),
        "reporter_email": "reporter@test.com",
        "company_id": None,
        "type": "manual",
        "subject": "No carga la jornada",
        "description": "Al abrir el parte aparece una pantalla en blanco.",
        "url": "/jornadas",
        "technical_detail": None,
        "user_agent": "test-agent",
    }
    data.update(overrides)
    return data


@pytest.mark.asyncio
async def test_reporte_manual_se_guarda_con_status_nuevo_y_notifica():
    """Issue #59: el caso de uso guarda el reporte con status 'nuevo' y created_at UTC, y notifica."""
    repo = InMemorySupportRepository()
    notifier = RecordingNotifier()
    limiter = StubRateLimiter(allowed=True)
    use_case = CreateSupportReportUseCase(repo, notifier, limiter)
    data = _payload()

    report_id = await use_case.execute(**data)

    assert len(repo.saved) == 1
    saved = repo.saved[0]
    assert saved.id == report_id
    assert saved.status == "nuevo"
    assert saved.type == "manual"
    assert saved.user_id == data["user_id"]
    assert saved.created_at.tzinfo is not None
    assert saved.created_at.utcoffset().total_seconds() == 0
    assert isinstance(saved.created_at, datetime)
    assert limiter.calls == [data["user_id"]]
    assert len(notifier.calls) == 1
    notified_report, notified_email = notifier.calls[0]
    assert notified_report.id == report_id
    assert notified_email == data["reporter_email"]


@pytest.mark.asyncio
async def test_rate_limit_excedido_lanza_excepcion_sin_guardar_ni_notificar():
    """Issue #59: si el rate limiter deniega, no se guarda ni se notifica nada."""
    repo = InMemorySupportRepository()
    notifier = RecordingNotifier()
    use_case = CreateSupportReportUseCase(repo, notifier, StubRateLimiter(allowed=False))

    with pytest.raises(RateLimitExceededException):
        await use_case.execute(**_payload())

    assert repo.saved == []
    assert notifier.calls == []


@pytest.mark.asyncio
async def test_fallo_del_notificador_no_impide_devolver_id_ni_guardar():
    """Issue #59: un fallo de notificacion se registra y el reporte, ya guardado, devuelve su id."""
    repo = InMemorySupportRepository()
    notifier = RecordingNotifier(error=RuntimeError("SMTP caido"))
    use_case = CreateSupportReportUseCase(repo, notifier, StubRateLimiter(allowed=True))

    report_id = await use_case.execute(**_payload())

    assert isinstance(report_id, str) and report_id
    assert len(repo.saved) == 1
    assert repo.saved[0].id == report_id
    assert len(notifier.calls) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "overrides",
    [
        {"subject": None},
        {"subject": "   "},
        {"description": None},
        {"description": "  \t "},
        {"subject": None, "description": None},
    ],
    ids=["sin-subject", "subject-espacios", "sin-description", "description-espacios", "sin-ambos"],
)
async def test_reporte_manual_sin_subject_o_description_valido_lanza_validacion(overrides):
    """Issue #59: un reporte manual exige subject y description no vacios (tras quitar espacios)."""
    repo = InMemorySupportRepository()
    notifier = RecordingNotifier()
    use_case = CreateSupportReportUseCase(repo, notifier, StubRateLimiter(allowed=True))

    with pytest.raises(ValidationDomainException):
        await use_case.execute(**_payload(**overrides))

    assert repo.saved == []
    assert notifier.calls == []


@pytest.mark.asyncio
async def test_reporte_de_error_sin_subject_ni_description_se_guarda():
    """Issue #59: un reporte de tipo 'error' no exige subject ni description; guarda technical_detail."""
    repo = InMemorySupportRepository()
    use_case = CreateSupportReportUseCase(repo, RecordingNotifier(), StubRateLimiter(allowed=True))
    detail = {"endpoint": "/v2/jornadas", "method": "GET", "status": 500, "request_id": "req-abc12345"}

    report_id = await use_case.execute(
        **_payload(type="error", subject=None, description=None, technical_detail=detail)
    )

    assert len(repo.saved) == 1
    saved = repo.saved[0]
    assert saved.id == report_id
    assert saved.type == "error"
    assert saved.subject is None
    assert saved.description is None
    assert saved.technical_detail == detail
    assert saved.status == "nuevo"
