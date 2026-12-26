"""Caso de uso de aviso al PA por alta publica (issue #469, seccion B) con dobles en memoria.

Reglas: #469 seccion B (ventana de 60 minutos desde now(), decision de la politica de rafagas, un unico encolado
por llamada con kind pa_user_registered y el conteo cuando hay resumen).
"""

from datetime import UTC, datetime, timedelta

from src.push.application.use_cases.notify_public_registration import NotifyPublicRegistrationUseCase
from src.push.domain.ports.registration_activity_port import RegistrationActivityPort

NOW = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


class FakeActivity(RegistrationActivityPort):
    def __init__(self, count: int = 0, summary_sent: bool = False):
        self.count = count
        self.summary_sent = summary_sent
        self.count_since: list[datetime] = []
        self.summary_since: list[datetime] = []

    async def count_registrations_since(self, since: datetime) -> int:
        self.count_since.append(since)
        return self.count

    async def summary_sent_since(self, since: datetime) -> bool:
        self.summary_since.append(since)
        return self.summary_sent


class FakeEnqueue:
    def __init__(self):
        self.calls: list[dict] = []

    async def execute(self, **kwargs) -> list[str]:
        self.calls.append(kwargs)
        return ["evento"]


def _use_case(activity: FakeActivity, enqueue: FakeEnqueue) -> NotifyPublicRegistrationUseCase:
    return NotifyPublicRegistrationUseCase(activity=activity, enqueue=enqueue, now=lambda: NOW)


# --- Ventana y consultas al puerto ---


async def test_consulta_la_ventana_de_60_minutos_desde_now():
    """#469 seccion B: since = now() - 60 minutos, el mismo para el conteo y para el resumen."""
    activity = FakeActivity(count=1)

    await _use_case(activity, FakeEnqueue()).execute()

    expected_since = NOW - timedelta(minutes=60)
    assert activity.count_since == [expected_since]
    assert activity.summary_since == [expected_since]


# --- Decision y encolado ---


async def test_alta_suelta_encola_aviso_individual_con_conteo_nulo():
    """#469 seccion B: hasta 10 altas, se encola kind pa_user_registered sin conteo (aviso individual)."""
    enqueue = FakeEnqueue()

    await _use_case(FakeActivity(count=3), enqueue).execute()

    assert len(enqueue.calls) == 1
    assert enqueue.calls[0]["kind"] == "pa_user_registered"
    assert enqueue.calls[0]["count"] is None


async def test_alta_numero_10_sigue_siendo_aviso_individual():
    """#469 seccion A/B: el limite es inclusivo; la 10.a alta aun genera aviso individual."""
    enqueue = FakeEnqueue()

    await _use_case(FakeActivity(count=10), enqueue).execute()

    assert enqueue.calls == [{"kind": "pa_user_registered", "count": None}]


async def test_alta_11_sin_resumen_encola_resumen_con_el_conteo():
    """#469 seccion B: la 11.a alta en la ventana, sin resumen previo, encola un unico resumen con count=11."""
    enqueue = FakeEnqueue()

    await _use_case(FakeActivity(count=11, summary_sent=False), enqueue).execute()

    assert len(enqueue.calls) == 1
    assert enqueue.calls[0] == {"kind": "pa_user_registered", "count": 11}


async def test_rafaga_con_resumen_ya_enviado_no_encola_nada():
    """#469 seccion B: 12.a alta con resumen ya enviado en la ventana no encola ningun aviso."""
    enqueue = FakeEnqueue()

    await _use_case(FakeActivity(count=12, summary_sent=True), enqueue).execute()

    assert enqueue.calls == []


async def test_encolado_se_llama_exactamente_una_vez_por_alta():
    """#469 seccion B: una llamada a execute produce como mucho un encolado."""
    enqueue = FakeEnqueue()

    await _use_case(FakeActivity(count=2), enqueue).execute()

    assert len(enqueue.calls) == 1
