"""Caso de uso CreateSupportReportUseCase con dobles en memoria (issue #59).

Los puertos (repositorio, notificador, rate limiter) se sustituyen por implementaciones en memoria:
no hay BD, ni SMTP, ni Redis en estas pruebas.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from src.audit.domain.ports.audit_port import AuditLogPort
from src.shared.domain.domain_exceptions import (
    EntityNotFoundException,
    RateLimitExceededException,
    ValidationDomainException,
)
from src.support.application.use_cases.create_support_report import CreateSupportReportUseCase
from src.support.application.use_cases.get_support_report import GetSupportReportUseCase
from src.support.application.use_cases.list_support_reports import ListSupportReportsUseCase
from src.support.application.use_cases.update_support_report_status import UpdateSupportReportStatusUseCase
from src.support.domain.entities.support_report import SupportReport, SupportReportView
from src.support.domain.ports.support_notifier_port import SupportNotifierPort
from src.support.domain.ports.support_rate_limiter_port import SupportRateLimiterPort
from src.support.domain.ports.support_report_repository_port import SupportReportRepositoryPort


class InMemorySupportRepository(SupportReportRepositoryPort):
    def __init__(self):
        self.saved: list[SupportReport] = []
        self.user_emails: dict[str, str] = {}
        self.company_names: dict[str, str] = {}
        self.events: list[str] = []

    async def add(self, report: SupportReport) -> SupportReport:
        self.saved.append(report)
        return report

    def _to_view(self, report: SupportReport) -> SupportReportView:
        return SupportReportView(
            id=report.id,
            user_id=report.user_id,
            user_email=self.user_emails.get(report.user_id),
            company_id=report.company_id,
            company_name=self.company_names.get(report.company_id) if report.company_id else None,
            type=report.type,
            subject=report.subject,
            description=report.description,
            url=report.url,
            technical_detail=report.technical_detail,
            user_agent=report.user_agent,
            status=report.status,
            created_at=report.created_at,
        )

    async def list_reports(
        self,
        *,
        status: str | None = None,
        type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[int, list[SupportReportView]]:
        filtered = [
            r
            for r in self.saved
            if (status is None or r.status == status) and (type is None or r.type == type)
        ]
        ordered = sorted(filtered, key=lambda r: (r.created_at, r.id), reverse=True)
        return len(ordered), [self._to_view(r) for r in ordered[offset : offset + limit]]

    async def get_by_id(self, report_id: str) -> SupportReportView | None:
        for report in self.saved:
            if report.id == report_id:
                return self._to_view(report)
        return None

    async def update_status(self, report_id: str, status: str) -> SupportReportView | None:
        self.events.append("update_status")
        for report in self.saved:
            if report.id == report_id:
                report.status = status
                return self._to_view(report)
        return None


class RecordingAuditLog(AuditLogPort):
    def __init__(self, events: list[str] | None = None):
        self.calls: list[dict] = []
        self.events = events if events is not None else []
        self.commits = 0

    async def record(self, **kwargs):
        self.events.append("audit_record")
        self.calls.append(kwargs)
        return uuid.uuid4()

    async def commit(self) -> None:
        self.commits += 1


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


def _make_report(
    *,
    report_id: str | None = None,
    user_id: str | None = None,
    company_id: str | None = None,
    type: str = "manual",
    status: str = "nuevo",
    minutes: int = 0,
) -> SupportReport:
    return SupportReport(
        id=report_id or str(uuid.uuid4()),
        user_id=user_id or str(uuid.uuid4()),
        company_id=company_id,
        type=type,
        subject="Asunto" if type == "manual" else None,
        description="Descripcion" if type == "manual" else None,
        url="/dashboard",
        technical_detail={"status": 500} if type == "error" else None,
        user_agent="agent/1.0",
        status=status,
        created_at=datetime(2026, 4, 1, 12, 0, 0, tzinfo=UTC) + timedelta(minutes=minutes),
    )


@pytest.mark.asyncio
async def test_list_support_reports_ordena_filtra_y_pagina():
    """Issue #359: ordena por created_at desc, filtra por status/type y pagina."""
    repo = InMemorySupportRepository()
    u1, u2 = str(uuid.uuid4()), str(uuid.uuid4())
    c1 = str(uuid.uuid4())
    repo.user_emails = {u1: "uno@test.com", u2: "dos@test.com"}
    repo.company_names = {c1: "Escuela Uno"}

    r_old = _make_report(user_id=u1, company_id=c1, type="manual", status="nuevo", minutes=0)
    r_mid = _make_report(user_id=u2, company_id=None, type="error", status="nuevo", minutes=5)
    r_new = _make_report(user_id=u1, company_id=c1, type="manual", status="resuelto", minutes=10)
    repo.saved.extend([r_old, r_mid, r_new])

    use_case = ListSupportReportsUseCase(repo)
    total, items = await use_case.execute(limit=2, offset=0)
    assert total == 3
    assert [i.id for i in items] == [r_new.id, r_mid.id]
    assert items[0].user_email == "uno@test.com"
    assert items[0].company_name == "Escuela Uno"
    assert items[1].company_name is None

    total_new, only_new = await use_case.execute(status="nuevo")
    assert total_new == 2
    assert [i.id for i in only_new] == [r_mid.id, r_old.id]

    total_err, only_err = await use_case.execute(type="error")
    assert total_err == 1
    assert [i.id for i in only_err] == [r_mid.id]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kwargs",
    [
        {"status": "invalido"},
        {"type": "otro"},
        {"limit": 0},
        {"limit": 201},
        {"offset": -1},
    ],
)
async def test_list_support_reports_valida_parametros(kwargs):
    use_case = ListSupportReportsUseCase(InMemorySupportRepository())
    with pytest.raises(ValidationDomainException):
        await use_case.execute(**kwargs)


@pytest.mark.asyncio
async def test_get_support_report_devuelve_vista_o_404():
    repo = InMemorySupportRepository()
    report = _make_report()
    repo.saved.append(report)
    use_case = GetSupportReportUseCase(repo)

    found = await use_case.execute(report.id)
    assert found.id == report.id

    with pytest.raises(EntityNotFoundException):
        await use_case.execute(str(uuid.uuid4()))


@pytest.mark.asyncio
async def test_update_support_report_status_cambia_estado_y_audita_antes_de_guardar():
    """Issue #359, R-AUD-01: audita antes de actualizar; repetir estado es idempotente."""
    repo = InMemorySupportRepository()
    audit_log = RecordingAuditLog(events=repo.events)
    company_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    actor_id = str(uuid.uuid4())
    report = _make_report(user_id=user_id, company_id=company_id, status="nuevo")
    repo.saved.append(report)
    use_case = UpdateSupportReportStatusUseCase(repo, audit_log)

    updated = await use_case.execute(actor_id=actor_id, report_id=report.id, status="resuelto")
    assert updated.status == "resuelto"
    assert repo.events == ["audit_record", "update_status"]
    assert len(audit_log.calls) == 1
    call = audit_log.calls[0]
    assert call["action"] == "support_report.status_changed"
    assert call["actor_id"] == actor_id
    assert call["company_id"] == company_id
    assert call["target_user_id"] == user_id
    assert call["old_value"] == {"status": "nuevo"}
    assert call["new_value"] == {"status": "resuelto"}
    assert call["extra"] == {"support_report_id": report.id}

    # Repetir el mismo estado no escribe ni audita
    same = await use_case.execute(actor_id=actor_id, report_id=report.id, status="resuelto")
    assert same.status == "resuelto"
    assert len(audit_log.calls) == 1
    assert repo.events == ["audit_record", "update_status"]

    # Reabrir
    reopened = await use_case.execute(actor_id=actor_id, report_id=report.id, status="nuevo")
    assert reopened.status == "nuevo"
    assert len(audit_log.calls) == 2
    assert audit_log.calls[1]["old_value"] == {"status": "resuelto"}
    assert audit_log.calls[1]["new_value"] == {"status": "nuevo"}


@pytest.mark.asyncio
async def test_update_support_report_status_valida_estado_y_existencia():
    repo = InMemorySupportRepository()
    audit_log = RecordingAuditLog(events=repo.events)
    use_case = UpdateSupportReportStatusUseCase(repo, audit_log)

    with pytest.raises(ValidationDomainException):
        await use_case.execute(actor_id=str(uuid.uuid4()), report_id=str(uuid.uuid4()), status="otro")

    with pytest.raises(EntityNotFoundException):
        await use_case.execute(actor_id=str(uuid.uuid4()), report_id=str(uuid.uuid4()), status="resuelto")

    assert audit_log.calls == []
