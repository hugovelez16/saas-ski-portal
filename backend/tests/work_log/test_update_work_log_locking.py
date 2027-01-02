"""
Bloqueo de turnos en la edicion (#591).

La edicion de un turno (o de su grupo) debe leerlo con FOR UPDATE antes de calcular, para no pisar los
importes que confirma en paralelo recalculate_missing_extras (R-TAR-31). Todo bloqueo de turnos se adquiere
en orden de id ascendente, y list_member_range sigue devolviendo en orden (start_date, start_time, id).

Los tests de la parte SQLite usan la fixture `db`. Los de concurrencia real necesitan PostgreSQL
(TEST_DATABASE_URL) y se saltan sin esa variable.
"""

import asyncio
import os
import re
import threading
import uuid
from datetime import date, time

import models
import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository
from src.company.infrastructure.company_repository import SqlAlchemyCompanyRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository
from src.shared.domain.domain_exceptions import EntityNotFoundException
from src.work_log.application.use_cases.update_work_log import UpdateWorkLogUseCase
from src.work_log.domain.ports.dashboard_cache_port import DashboardCachePort
from src.work_log.infrastructure.work_log_repository import SqlAlchemyWorkLogRepository

from tests.factories import make_company, make_member, make_user, make_work_log

RATES = {"particular": {"base_rate": 20}}
WRITE_ERROR = "fallo simulado al escribir"
RECALC_NET = 123.0
RECALC_GROSS = 150.0
NEW_DESCRIPTION = "nueva descripcion"
LOCK_WAIT_SECONDS = 10
JOIN_TIMEOUT_SECONDS = 30


class _NoopCache(DashboardCachePort):
    """Cache sin efecto: estos tests no comprueban invalidacion."""

    def invalidate_company(self, company_id: str) -> None:
        return None


class _SpyRepo(SqlAlchemyWorkLogRepository):
    """Repositorio real que registra las lecturas (con sus argumentos), los release_locks y puede fallar al escribir."""

    def __init__(self, db):
        super().__init__(db)
        self.reads: list[tuple[str, dict]] = []
        self.release_calls = 0
        self.fail_writes = False

    async def get_in_company(self, log_id, company_id, **kwargs):
        self.reads.append(("get_in_company", kwargs))
        return await super().get_in_company(log_id, company_id, **kwargs)

    async def list_group(self, company_id, group_id, **kwargs):
        self.reads.append(("list_group", kwargs))
        return await super().list_group(company_id, group_id, **kwargs)

    async def release_locks(self):
        self.release_calls += 1
        await super().release_locks()

    async def update(self, log):
        if self.fail_writes:
            raise RuntimeError(WRITE_ERROR)
        return await super().update(log)

    async def update_many(self, logs):
        if self.fail_writes:
            raise RuntimeError(WRITE_ERROR)
        return await super().update_many(logs)

    def locked_reads(self) -> list[str]:
        return [name for name, kwargs in self.reads if kwargs.get("for_update") is True]


class _ConfirmRecalcAfterFirstRead(_SpyRepo):
    """Tras la primera lectura sin bloqueo, otra transaccion confirma importes nuevos del turno (recalculo)."""

    def __init__(self, db):
        super().__init__(db)
        self._fired = False

    async def get_in_company(self, log_id, company_id, **kwargs):
        log = await super().get_in_company(log_id, company_id, **kwargs)
        if not self._fired and not kwargs.get("for_update"):
            self._fired = True
            row = self.db.query(models.WorkLog).filter(models.WorkLog.id == log_id).one()
            row.net_amount = RECALC_NET
            row.gross_amount = RECALC_GROSS
            self.db.commit()
        return log


def _use_case(db, repo) -> UpdateWorkLogUseCase:
    return UpdateWorkLogUseCase(
        work_log_repo=repo,
        company_repo=SqlAlchemyCompanyRepository(db),
        member_repo=SqlAlchemyCompanyMemberRepository(db),
        user_repo=SqlAlchemyUserRepository(db),
        cache=_NoopCache(),
    )


def _setup_company_with_group(db):
    """Empresa con un miembro activo y tres turnos: dos del mismo grupo y uno suelto."""
    company = make_company(db)
    user = make_user(db)
    make_member(db, user, company, rates_config=RATES)
    group_id = str(uuid.uuid4())
    log1 = make_work_log(db, user, company, extra_data={"group_id": group_id})
    log2 = make_work_log(db, user, company, start_date=date(2026, 1, 11), extra_data={"group_id": group_id})
    single = make_work_log(db, user, company, start_date=date(2026, 1, 12))
    return company, user, log1, log2, single


def _order_by(statement: str) -> str:
    """Clausula ORDER BY del SQL, sin el FOR UPDATE que PostgreSQL añade al final."""
    match = re.search(r"ORDER BY (.+?)(\s+FOR UPDATE.*)?$", statement, re.S)
    return match.group(1).strip() if match else ""


def _only_id(order_by: str) -> bool:
    """True si el ORDER BY es solo la columna id (sin start_date ni start_time delante)."""
    parts = [part.strip() for part in order_by.split(",")]
    return len(parts) == 1 and parts[0].endswith(".id")


def _pause(seconds: float) -> None:
    threading.Event().wait(seconds)


# ---------------------------------------------------------------------------
# 1. Bloqueo pedido en la edicion suelta y de grupo
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_single_edit_reads_the_log_with_for_update(db):
    # #591: la edicion suelta lee el turno con FOR UPDATE antes de calcular y escribir
    company, _, log1, _, _ = _setup_company_with_group(db)
    repo = _SpyRepo(db)

    await _use_case(db, repo).execute(
        work_log_id=str(log1.id),
        company_id=str(company.id),
        changes={"description": "suelta"},
        apply_to_group=False,
        recalculate_with_current_rates=False,
    )

    assert "get_in_company" in repo.locked_reads()


@pytest.mark.asyncio
async def test_group_edit_locks_the_group_without_locking_the_single_log_first(db):
    # #591: con apply_to_group el grupo se bloquea con list_group(for_update=True) y no hay
    # get_in_company(for_update=True) antes de esa lectura
    company, _, log1, _, _ = _setup_company_with_group(db)
    repo = _SpyRepo(db)

    await _use_case(db, repo).execute(
        work_log_id=str(log1.id),
        company_id=str(company.id),
        changes={"description": "grupo"},
        apply_to_group=True,
        recalculate_with_current_rates=False,
    )

    assert "list_group" in repo.locked_reads()
    assert "get_in_company" not in repo.locked_reads()


# ---------------------------------------------------------------------------
# 2. release_locks en todas las salidas
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scenario",
    [
        "exito_suelta",
        "exito_grupo",
        "turno_inexistente",
        "error_validacion_suelta",
        "error_validacion_grupo",
        "error_escritura",
    ],
)
async def test_release_locks_on_every_exit(db, scenario):
    # #591: release_locks se llama en exito, turno inexistente, error de calculo/validacion y error al escribir
    company, _, log1, _, _ = _setup_company_with_group(db)
    repo = _SpyRepo(db)
    use_case = _use_case(db, repo)
    kwargs = {
        "company_id": str(company.id),
        "work_log_id": str(log1.id),
        "changes": {"description": "x"},
        "apply_to_group": False,
        "recalculate_with_current_rates": False,
    }
    if scenario == "exito_grupo":
        kwargs["apply_to_group"] = True
    elif scenario == "turno_inexistente":
        kwargs["work_log_id"] = str(uuid.uuid4())
    elif scenario == "error_validacion_suelta":
        kwargs["changes"] = {"start_date": date(2026, 1, 20)}
    elif scenario == "error_validacion_grupo":
        kwargs["apply_to_group"] = True
        kwargs["changes"] = {"start_date": date(2026, 1, 20)}
    elif scenario == "error_escritura":
        repo.fail_writes = True

    expected_error = {
        "turno_inexistente": EntityNotFoundException,
        "error_validacion_suelta": ValueError,
        "error_validacion_grupo": ValueError,
        "error_escritura": RuntimeError,
    }.get(scenario)

    if expected_error is None:
        await use_case.execute(**kwargs)
    else:
        with pytest.raises(expected_error):
            await use_case.execute(**kwargs)

    assert repo.release_calls >= 1


# ---------------------------------------------------------------------------
# 3. No sobrescribe un recalculo confirmado entre la lectura sin bloqueo y la bloqueada
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_edit_does_not_overwrite_amounts_confirmed_after_the_unlocked_read(db):
    # #591, R-TAR-31 y R-TUR-17: un recalculo confirmado tras la primera lectura no se pisa al editar solo la descripcion
    company, _, log1, _, _ = _setup_company_with_group(db)
    repo = _ConfirmRecalcAfterFirstRead(db)

    result = await _use_case(db, repo).execute(
        work_log_id=str(log1.id),
        company_id=str(company.id),
        changes={"description": NEW_DESCRIPTION},
        apply_to_group=False,
        recalculate_with_current_rates=False,
    )

    db.expire_all()
    stored = db.query(models.WorkLog).filter(models.WorkLog.id == log1.id).one()
    assert stored.description == NEW_DESCRIPTION
    assert float(stored.net_amount) == RECALC_NET
    assert float(stored.gross_amount) == RECALC_GROSS
    assert float(result.log.net_amount) == RECALC_NET


# ---------------------------------------------------------------------------
# 4. Orden de bloqueo y orden de salida (SQLite: se captura el SQL)
# ---------------------------------------------------------------------------


def _capture_sql(engine):
    statements: list[str] = []

    def _record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", _record)
    return statements, lambda: event.remove(engine, "before_cursor_execute", _record)


def test_list_group_for_update_orders_by_id(db):
    # #591: el bloqueo de un grupo se adquiere en orden de id ascendente
    company, _, log1, _, _ = _setup_company_with_group(db)
    repo = SqlAlchemyWorkLogRepository(db)
    statements, stop = _capture_sql(db.get_bind())
    try:
        asyncio.run(repo.list_group(str(company.id), str(log1.extra_data["group_id"]), for_update=True))
    finally:
        stop()

    selects = [s for s in statements if "work_logs" in s and "ORDER BY" in s]
    assert selects, "list_group no emitio un SELECT ordenado sobre work_logs"
    for statement in selects:
        assert _only_id(_order_by(statement)), _order_by(statement)
        assert "start_date" not in _order_by(statement)


def test_list_member_range_for_update_locks_by_id_order(db):
    # #591: list_member_range(for_update=True) bloquea en orden de id, no en orden de fechas
    company, user, _, _, _ = _setup_company_with_group(db)
    repo = SqlAlchemyWorkLogRepository(db)
    statements, stop = _capture_sql(db.get_bind())
    try:
        asyncio.run(
            repo.list_member_range(str(company.id), str(user.id), date(2026, 1, 1), date(2026, 1, 31), for_update=True)
        )
    finally:
        stop()

    selects = [s for s in statements if "work_logs" in s and "ORDER BY" in s]
    assert len(selects) == 2, f"se esperaban la lectura que bloquea y la de salida: {selects}"
    # La primera es la lectura que bloquea (sin FOR UPDATE en SQLite): solo ordena por id
    assert _only_id(_order_by(selects[0])), _order_by(selects[0])
    # La segunda relee las mismas filas en el orden de fechas de salida
    assert "start_date" in _order_by(selects[1]), _order_by(selects[1])


@pytest.mark.asyncio
async def test_list_member_range_still_returns_date_order(db):
    # #591: list_member_range sigue devolviendo en orden (start_date, start_time, id), con y sin bloqueo
    company = make_company(db)
    user = make_user(db)
    make_member(db, user, company, rates_config=RATES)
    late = make_work_log(db, user, company, start_date=date(2026, 1, 12), start_time=time(9, 0))
    same_day_later = make_work_log(db, user, company, start_date=date(2026, 1, 10), start_time=time(13, 0))
    early = make_work_log(db, user, company, start_date=date(2026, 1, 10), start_time=time(8, 0))
    repo = SqlAlchemyWorkLogRepository(db)

    for for_update in (False, True):
        logs = await repo.list_member_range(
            str(company.id), str(user.id), date(2026, 1, 1), date(2026, 1, 31), for_update=for_update
        )
        assert [str(log.id) for log in logs] == [str(early.id), str(same_day_later.id), str(late.id)]
        await repo.release_locks()


# ---------------------------------------------------------------------------
# 5. PostgreSQL real: concurrencia y SQL de bloqueo
# ---------------------------------------------------------------------------


@pytest.fixture
def pg_engine():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("requiere PostgreSQL: define TEST_DATABASE_URL")
    engine = create_engine(url)

    @event.listens_for(engine, "connect")
    def _set_timeouts(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("SET lock_timeout = '5s'")
        cursor.execute("SET statement_timeout = '30s'")
        cursor.close()

    yield engine
    engine.dispose()


def _commit_fixture(engine) -> tuple[str, str, str]:
    """Empresa, usuario con membresia y un turno, confirmados para que otras sesiones los vean."""
    # #669: un unico commit, ningun otro worker ve el usuario sin membresia
    with engine.connect() as connection, connection.begin():
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            company = make_company(session)
            user = make_user(session)
            make_member(session, user, company, rates_config=RATES)
            log = make_work_log(session, user, company, extra_data={})
            return str(company.id), str(user.id), str(log.id)


def _drop_fixture(engine, company_id: str, user_id: str) -> None:
    with Session(engine) as session:
        session.query(models.WorkLog).filter(models.WorkLog.company_id == company_id).delete()
        session.query(models.CompanyMember).filter(models.CompanyMember.company_id == company_id).delete()
        session.query(models.User).filter(models.User.id == user_id).delete()
        session.query(models.Company).filter(models.Company.id == company_id).delete()
        session.commit()


def _wait_for_lock_wait(engine) -> str | None:
    """SQL de la primera sentencia sobre work_logs (UPDATE o SELECT ... FOR UPDATE) que espera un bloqueo.
    None si ninguna llega a esperar."""
    query = text(
        "SELECT query FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock' "
        "AND (query ILIKE 'UPDATE work_logs%' OR query ILIKE '%FOR UPDATE%') LIMIT 1"
    )
    for _ in range(LOCK_WAIT_SECONDS * 10):
        # Conexion nueva en cada sondeo: pg_stat_activity se cachea dentro de una transaccion
        with engine.connect() as connection:
            waiting = connection.execute(query).scalar_one_or_none()
        if waiting is not None:
            return waiting
        _pause(0.1)
    return None


@pytest.mark.postgres
def test_edit_waits_for_recalc_lock_and_keeps_its_amounts(pg_engine):
    # #591 y R-TAR-31: la edicion espera al bloqueo del recalculo y no pisa los importes que este confirma
    company_id, user_id, log_id = _commit_fixture(pg_engine)
    outcome: dict = {}
    recalc = Session(pg_engine)
    try:
        # Recalculo: bloquea el turno y fija importes nuevos sin confirmar todavia
        recalc_row = recalc.query(models.WorkLog).filter(models.WorkLog.id == log_id).with_for_update().one()
        recalc_row.net_amount = RECALC_NET
        recalc_row.gross_amount = RECALC_GROSS

        def _run_edit():
            session = Session(pg_engine)
            try:
                use_case = _use_case_for_session(session)
                outcome["result"] = asyncio.run(
                    use_case.execute(
                        work_log_id=log_id,
                        company_id=company_id,
                        changes={"description": NEW_DESCRIPTION},
                        apply_to_group=False,
                        recalculate_with_current_rates=False,
                    )
                )
            except BaseException as exc:  # noqa: BLE001 - se reporta en el hilo principal
                outcome["error"] = exc
            finally:
                session.close()

        thread = threading.Thread(target=_run_edit, daemon=True)
        thread.start()
        # La espera debe producirse en la lectura bloqueada (FOR UPDATE), antes de calcular el importe
        waiting_sql = _wait_for_lock_wait(pg_engine)
        assert waiting_sql is not None, f"la edicion no espero al bloqueo: alive={thread.is_alive()} {outcome!r}"
        assert "FOR UPDATE" in waiting_sql.upper(), f"la espera no esta en la lectura bloqueada: {waiting_sql[:60]}"

        recalc.commit()
        thread.join(timeout=JOIN_TIMEOUT_SECONDS)

        assert not thread.is_alive(), "la edicion no termino tras liberarse el bloqueo"
        assert "error" not in outcome, outcome.get("error")
        with Session(pg_engine) as check:
            stored = check.query(models.WorkLog).filter(models.WorkLog.id == log_id).one()
            assert stored.description == NEW_DESCRIPTION
            assert float(stored.net_amount) == RECALC_NET
            assert float(stored.gross_amount) == RECALC_GROSS
    finally:
        recalc.close()
        _drop_fixture(pg_engine, company_id, user_id)


def _use_case_for_session(session: Session) -> UpdateWorkLogUseCase:
    return _use_case(session, SqlAlchemyWorkLogRepository(session))


@pytest.mark.postgres
def test_for_update_sql_locks_rows_in_id_order(pg_engine):
    # #591: el SQL con FOR UPDATE de list_group y list_member_range ordena por id
    company_id, user_id, _ = _commit_fixture(pg_engine)
    try:
        session = Session(pg_engine)
        try:
            statements, stop = _capture_sql(pg_engine)
            try:
                repo = SqlAlchemyWorkLogRepository(session)
                asyncio.run(
                    repo.list_member_range(company_id, user_id, date(2026, 1, 1), date(2026, 1, 31), for_update=True)
                )
                asyncio.run(repo.list_group(company_id, "grupo-inexistente", for_update=True))
            finally:
                stop()
            locked = [s for s in statements if "work_logs" in s and "FOR UPDATE" in s]
            assert len(locked) == 2, statements
            for statement in locked:
                assert _only_id(_order_by(statement)), _order_by(statement)
        finally:
            session.close()
    finally:
        _drop_fixture(pg_engine, company_id, user_id)


@pytest.mark.postgres
def test_commit_fixture_confirma_en_una_sola_transaccion(pg_engine):
    # #669: _commit_fixture confirma todo el fixture en una unica transaccion (un solo commit)
    commits: list[int] = []

    def _contar_commit(_connection):
        commits.append(1)

    event.listen(pg_engine, "commit", _contar_commit)
    company_id = user_id = None
    try:
        company_id, user_id, _ = _commit_fixture(pg_engine)
        assert len(commits) == 1, f"commits de _commit_fixture: {len(commits)}"
    finally:
        event.remove(pg_engine, "commit", _contar_commit)
        if company_id is not None:
            _drop_fixture(pg_engine, company_id, user_id)
