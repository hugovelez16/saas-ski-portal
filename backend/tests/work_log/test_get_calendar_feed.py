"""Caso de uso del feed iCal (issue #128, seccion 4): token -> alcance -> turnos -> ICS, con fakes en memoria."""

import secrets
import uuid
from datetime import UTC, date, datetime

import pytest
from src.membership.domain.entities.calendar_feed_token import hash_calendar_feed_token
from src.work_log.application.use_cases.get_calendar_feed import (
    CALENDAR_FEED_MAX_EVENTS,
    GetCalendarFeedUseCase,
    calendar_feed_range,
)
from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.ports.calendar_feed_access_port import CalendarFeedScope

HOY = datetime(2026, 12, 8, 10, 30, tzinfo=UTC)


class _FakeAccess:
    def __init__(self, scope: CalendarFeedScope | None):
        self.scope = scope
        self.calls: list[str] = []

    async def resolve(self, token_hash: str):
        self.calls.append(token_hash)
        return self.scope


class _FakeQuery:
    def __init__(self, items=(), definitions=None):
        self.items = list(items)
        self.definitions = definitions if definitions is not None else {}
        self.calls: list[tuple] = []
        self.company_work_types_calls: list[str] = []

    async def list(self, f, skip, limit):
        self.calls.append((f, skip, limit))
        return list(self.items)

    async def company_work_types(self, company_id: str):
        self.company_work_types_calls.append(company_id)
        return self.definitions


def _scope() -> CalendarFeedScope:
    return CalendarFeedScope(user_id=str(uuid.uuid4()), company_id=str(uuid.uuid4()), company_name="Escuela Norte")


def _turno(**overrides) -> WorkLog:
    datos = {
        "user_id": str(uuid.uuid4()),
        "type": "particular",
        "start_date": date(2026, 12, 10),
        "end_date": date(2026, 12, 10),
        "id": str(uuid.uuid4()),
        "start_time": None,
        "end_time": None,
    }
    datos.update(overrides)
    return WorkLog(**datos)


def _caso(access: _FakeAccess, query: _FakeQuery) -> GetCalendarFeedUseCase:
    return GetCalendarFeedUseCase(access=access, query=query, clock=lambda: HOY)


# ---------------------------------------------------------------- formato del token


@pytest.mark.parametrize(
    "raw_token",
    [
        pytest.param("", id="vacio"),
        pytest.param("a" * 129, id="mas_de_128"),
        pytest.param("abc.def", id="punto_fuera_del_alfabeto"),
        pytest.param("con espacio", id="espacio"),
        pytest.param("a/b", id="barra"),
        pytest.param("ñandu-token", id="no_ascii"),
    ],
)
async def test_token_con_formato_invalido_devuelve_none_sin_consultar(raw_token):
    """R-ACC-98, #128 (seccion 4): formato invalido -> None sin llamar a resolve ni a la query."""
    access = _FakeAccess(_scope())
    query = _FakeQuery()

    resultado = await _caso(access, query).execute(raw_token)

    assert resultado is None
    assert access.calls == []
    assert query.calls == []
    assert query.company_work_types_calls == []


async def test_token_de_128_caracteres_con_alfabeto_valido_se_consulta():
    """R-ACC-98, #128 (seccion 4): el limite de 128 caracteres y el alfabeto [A-Za-z0-9_-] son aceptados."""
    access = _FakeAccess(None)

    resultado = await _caso(access, _FakeQuery()).execute("A_z-0" * 25 + "abc")

    assert resultado is None
    assert len(access.calls) == 1


# ---------------------------------------------------------------- resolucion


async def test_resolve_recibe_el_hash_del_token_y_no_el_token():
    """R-ACC-97, #128 (seccion 4): se busca por hash; el token en claro no sale del caso de uso."""
    raw = secrets.token_urlsafe(32)
    access = _FakeAccess(None)

    await _caso(access, _FakeQuery()).execute(raw)

    assert access.calls == [hash_calendar_feed_token(raw)]
    assert raw not in access.calls


async def test_token_sin_fila_o_inactivo_devuelve_none_sin_consultar_turnos():
    """R-ACC-98, R-MEM-17, R-MEM-08, R-ACC-19, #128 (seccion 4): resolve None (token inexistente, usuario, membresia o empresa inactivos) -> None."""
    query = _FakeQuery([_turno()])

    resultado = await _caso(_FakeAccess(None), query).execute(secrets.token_urlsafe(32))

    assert resultado is None
    assert query.calls == []
    assert query.company_work_types_calls == []


# ---------------------------------------------------------------- filtro y rango


async def test_filtro_usa_usuario_y_empresa_del_alcance_y_rango_de_hoy():
    """R-TUR-28, R-ACC-97, #128 (seccion 4): user_id y company_id salen del alcance; rango = calendar_feed_range(hoy)."""
    alcance = _scope()
    query = _FakeQuery()

    await _caso(_FakeAccess(alcance), query).execute(secrets.token_urlsafe(32))

    assert len(query.calls) == 1
    filtro, skip, limit = query.calls[0]
    assert filtro.user_id == alcance.user_id
    assert filtro.company_id == alcance.company_id
    assert filtro.start_date == date(2026, 9, 8)
    assert filtro.end_date == date(2027, 12, 8)
    assert skip == 0
    assert limit == CALENDAR_FEED_MAX_EVENTS == 5000
    assert query.company_work_types_calls == [alcance.company_id]


async def test_salida_es_calendario_con_nombre_de_empresa_y_turnos_devueltos():
    """R-ACC-98, #128 (seccion 4): la salida es un VCALENDAR con X-WR-CALNAME de la empresa y un VEVENT por turno."""
    turno = _turno()
    body = await _caso(_FakeAccess(_scope()), _FakeQuery([turno])).execute(secrets.token_urlsafe(32))

    assert body is not None
    assert body.startswith("BEGIN:VCALENDAR\r\n")
    assert "X-WR-CALNAME:Turnos - Escuela Norte\r\n" in body
    assert f"UID:{turno.id}@saas-ski-portal\r\n" in body


async def test_summary_usa_etiqueta_de_la_empresa_del_token_y_mantiene_descripcion():
    """R-ACC-98, R-ACC-97, R-ACC-33, #375: SUMMARY usa label de worklog_definitions de la empresa del token y conserva DESCRIPTION."""
    alcance = _scope()
    turno = _turno(type="dias_sueltos", description="Clases de iniciacion")
    query = _FakeQuery(
        [turno],
        definitions={"dias_sueltos": {"label": "Dias sueltos", "unit": "days"}},
    )

    body = await _caso(_FakeAccess(alcance), query).execute(secrets.token_urlsafe(32))

    assert body is not None
    assert query.company_work_types_calls == [alcance.company_id]
    lineas = body.split("\r\n")
    assert "SUMMARY:Dias sueltos" in lineas
    assert "SUMMARY:dias_sueltos" not in lineas
    assert "DESCRIPTION:Clases de iniciacion" in lineas
    assert "X-WR-CALNAME:Turnos - Escuela Norte" in lineas
    assert f"UID:{turno.id}@saas-ski-portal" in lineas


@pytest.mark.parametrize(
    "definitions",
    [
        pytest.param({}, id="sin_definicion"),
        pytest.param({"dias_sueltos": {"unit": "days"}}, id="sin_clave_label"),
        pytest.param({"dias_sueltos": {"label": "", "unit": "days"}}, id="label_vacio"),
        pytest.param({"dias_sueltos": {"label": None, "unit": "days"}}, id="label_none"),
        pytest.param({"dias_sueltos": "invalido"}, id="definicion_no_dict"),
        pytest.param(None, id="definitions_none"),
    ],
)
async def test_summary_usa_codigo_si_el_tipo_no_tiene_definicion_ni_etiqueta(definitions):
    """R-ACC-98, #375: si falta definicion o label valido, SUMMARY usa el codigo y sin descripcion no escribe DESCRIPTION."""
    turno = _turno(type="dias_sueltos", description=None)
    query = _FakeQuery([turno], definitions=definitions)

    body = await _caso(_FakeAccess(_scope()), query).execute(secrets.token_urlsafe(32))

    assert body is not None
    lineas = body.split("\r\n")
    assert "SUMMARY:dias_sueltos" in lineas
    assert not any(linea.startswith("DESCRIPTION:") for linea in lineas)


# ---------------------------------------------------------------- calendar_feed_range


@pytest.mark.parametrize(
    "hoy, esperado",
    [
        pytest.param(date(2026, 5, 31), (date(2026, 2, 28), date(2027, 5, 31)), id="31_mayo_a_28_feb"),
        pytest.param(date(2026, 12, 8), (date(2026, 9, 8), date(2027, 12, 8)), id="8_diciembre"),
        pytest.param(date(2028, 2, 29), (date(2027, 11, 29), date(2029, 2, 28)), id="29_feb_bisiesto"),
    ],
)
def test_calendar_feed_range_resta_3_meses_y_suma_12_ajustando_el_dia(hoy, esperado):
    """R-ACC-98, #128 (seccion 4): rango [hoy - 3 meses, hoy + 12 meses], ajustando al ultimo dia del mes."""
    assert calendar_feed_range(hoy) == esperado
