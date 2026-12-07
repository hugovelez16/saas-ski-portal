"""Casos de uso de Web Push (issue #96, Web Push F1) con dobles en memoria.

El repositorio y el emisor se sustituyen por implementaciones en memoria: no hay BD ni llamadas a
servicios push. La persistencia real (upsert, FK, unicidad) se prueba en los tests HTTP y de migracion.
"""

import dataclasses
import secrets
import uuid
from datetime import UTC, datetime

import pytest
from src.push.application.use_cases.list_push_subscriptions import ListPushSubscriptionsUseCase
from src.push.application.use_cases.send_test_push import SendTestPushUseCase
from src.push.application.use_cases.subscribe_push import SubscribePushUseCase
from src.push.application.use_cases.unsubscribe_push import UnsubscribePushUseCase
from src.push.domain.entities.push_subscription import PushSubscription, validate_push_endpoint
from src.push.domain.ports.push_sender_port import PushSenderPort, PushSendError, PushSubscriptionGoneError
from src.push.domain.ports.push_subscription_repository_port import PushSubscriptionRepositoryPort
from src.shared.domain.domain_exceptions import EntityNotFoundException, ValidationDomainException

VALID_ENDPOINT = "https://fcm.googleapis.com/fcm/send/abc123"
TEST_PAYLOAD = {"title": "Notificacion de prueba", "body": "Notificacion de prueba", "url": "/profile"}


class InMemoryPushRepository(PushSubscriptionRepositoryPort):
    """Repositorio en memoria con la semantica del puerto: upsert por endpoint, borrado por propietario."""

    def __init__(self):
        self.rows: list[PushSubscription] = []
        self.upserts: list[PushSubscription] = []
        self.successes: list[tuple[str, datetime]] = []
        self.disabled: list[tuple[str, datetime]] = []

    async def upsert(self, sub: PushSubscription) -> PushSubscription:
        self.upserts.append(sub)
        for index, row in enumerate(self.rows):
            if row.endpoint == sub.endpoint:
                updated = dataclasses.replace(
                    row,
                    user_id=sub.user_id,
                    p256dh=sub.p256dh,
                    auth=sub.auth,
                    user_agent=sub.user_agent,
                    disabled_at=None,
                )
                self.rows[index] = updated
                return updated
        self.rows.append(sub)
        return sub

    async def list_by_user(self, user_id: str) -> list[PushSubscription]:
        return [row for row in self.rows if row.user_id == user_id]

    async def list_active_by_user(self, user_id: str) -> list[PushSubscription]:
        return [row for row in self.rows if row.user_id == user_id and row.disabled_at is None]

    async def delete_owned(self, subscription_id: str, user_id: str) -> bool:
        for row in self.rows:
            if row.id == subscription_id and row.user_id == user_id:
                self.rows.remove(row)
                return True
        return False

    async def mark_success(self, subscription_id: str, at: datetime) -> None:
        self.successes.append((subscription_id, at))
        self._replace(subscription_id, last_success_at=at)

    async def mark_disabled(self, subscription_id: str, at: datetime) -> None:
        self.disabled.append((subscription_id, at))
        self._replace(subscription_id, disabled_at=at)

    def _replace(self, subscription_id: str, **changes) -> None:
        for index, row in enumerate(self.rows):
            if row.id == subscription_id:
                self.rows[index] = dataclasses.replace(row, **changes)


class RecordingPushSender(PushSenderPort):
    """Emisor en memoria: registra cada envio y lanza la excepcion configurada por endpoint."""

    def __init__(self, outcomes: dict | None = None):
        self.calls: list[tuple[str, dict]] = []
        self.outcomes = outcomes or {}

    async def send(self, subscription: PushSubscription, payload: dict) -> None:
        self.calls.append((subscription.endpoint, payload))
        error = self.outcomes.get(subscription.endpoint)
        if error is not None:
            raise error


def _sub(user_id: str, endpoint: str | None = None, disabled_at=None) -> PushSubscription:
    return PushSubscription(
        id=str(uuid.uuid4()),
        user_id=user_id,
        endpoint=endpoint or f"https://fcm.googleapis.com/fcm/send/{secrets.token_urlsafe(12)}",
        p256dh=secrets.token_urlsafe(65),
        auth=secrets.token_urlsafe(16),
        user_agent="test-agent",
        created_at=datetime.now(UTC),
        disabled_at=disabled_at,
    )


# ---------------------------------------------------------------- validate_push_endpoint

@pytest.mark.parametrize(
    "endpoint",
    [
        "https://fcm.googleapis.com/fcm/send/abc",
        "https://updates.push.services.mozilla.com/wpush/v2/abc",
        "https://web.push.apple.com/abc",
        "https://wns2-par02p.notify.windows.com/w/?token=abc",
        "https://edgecast.push.apple.com/abc",
        "https://fcm.googleapis.com:443/fcm/send/abc",
    ],
    ids=["fcm", "mozilla", "apple-web", "windows", "apple-subdominio", "puerto-443"],
)
def test_endpoint_de_servicio_permitido_se_acepta(endpoint):
    """Issue #96, criterio 1: hosts de FCM, Mozilla, Apple y Windows (y subdominios de Apple/Windows) son validos."""
    assert validate_push_endpoint(endpoint) == endpoint


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/abc",
        "https://evil.example.com/send/abc",
        "https://203.0.113.10/send/abc",
        "https://[2001:db8::1]/send/abc",
        "https://fcm.googleapis.com.evil.example/send/abc",
        "https://push.apple.com.evil.example/abc",
        "no-es-una-url",
        "https://evil.com\\@fcm.googleapis.com/x",
        "https://user:p@fcm.googleapis.com/x",
        "https://fcm.googleapis.com:8443/x",
        " https://fcm.googleapis.com/x",
        "https://fcm.googleapis.com/x\n",
        "https://[::1/x",
        "https://[fcm.googleapis.com]/x",
        "https://[::1]@fcm.googleapis.com/x",
        "https://.push.apple.com/x",
        "https://a..push.apple.com/x",
    ],
    ids=[
        "sin-https",
        "host-no-permitido",
        "ip-ipv4",
        "ip-ipv6",
        "sufijo-falso-fcm",
        "sufijo-falso-apple",
        "texto-libre",
        "barra-invertida-ssrf",
        "userinfo",
        "puerto-no-443",
        "espacio-inicial",
        "salto-de-linea-final",
        "ipv6-sin-cerrar",
        "corchetes-con-host-dns",
        "corchetes-con-userinfo",
        "etiqueta-vacia-inicial",
        "etiqueta-vacia-interna",
    ],
)
def test_endpoint_no_permitido_lanza_validation_domain_exception(endpoint):
    """Issue #96, criterio 1: endpoint sin https, host no permitido o host IP se rechaza con ValidationDomainException."""
    with pytest.raises(ValidationDomainException):
        validate_push_endpoint(endpoint)


# ---------------------------------------------------------------- SubscribePushUseCase

@pytest.mark.asyncio
async def test_alta_guarda_la_suscripcion_activa_y_devuelve_su_id():
    """Issue #96, criterio 1: el alta persiste user_id, endpoint, claves y user_agent, sin disabled_at."""
    repo = InMemoryPushRepository()
    user_id = str(uuid.uuid4())

    sub_id = await SubscribePushUseCase(repo).execute(
        user_id=user_id,
        endpoint=VALID_ENDPOINT,
        p256dh=secrets.token_urlsafe(65),
        auth=secrets.token_urlsafe(16),
        user_agent="test-agent",
    )

    assert isinstance(sub_id, str) and sub_id
    assert len(repo.rows) == 1
    saved = repo.rows[0]
    assert saved.id == sub_id
    assert saved.user_id == user_id
    assert saved.endpoint == VALID_ENDPOINT
    assert saved.user_agent == "test-agent"
    assert saved.disabled_at is None


@pytest.mark.asyncio
async def test_alta_con_endpoint_invalido_lanza_excepcion_sin_guardar():
    """Issue #96, criterio 1: un endpoint invalido se rechaza antes de tocar el repositorio."""
    repo = InMemoryPushRepository()

    with pytest.raises(ValidationDomainException):
        await SubscribePushUseCase(repo).execute(
            user_id=str(uuid.uuid4()),
            endpoint="https://evil.example.com/abc",
            p256dh=secrets.token_urlsafe(65),
            auth=secrets.token_urlsafe(16),
            user_agent=None,
        )

    assert repo.upserts == []
    assert repo.rows == []


@pytest.mark.asyncio
async def test_alta_repetida_reasigna_el_usuario_y_reactiva_sin_duplicar():
    """Issue #96, criterio 1: repetir el endpoint reasigna user_id, limpia disabled_at y conserva el id."""
    repo = InMemoryPushRepository()
    antiguo = _sub(str(uuid.uuid4()), endpoint=VALID_ENDPOINT, disabled_at=datetime.now(UTC))
    repo.rows.append(antiguo)
    nuevo_user = str(uuid.uuid4())

    sub_id = await SubscribePushUseCase(repo).execute(
        user_id=nuevo_user,
        endpoint=VALID_ENDPOINT,
        p256dh=secrets.token_urlsafe(65),
        auth=secrets.token_urlsafe(16),
        user_agent="otro-agente",
    )

    assert len(repo.rows) == 1
    assert sub_id == antiguo.id
    assert repo.rows[0].user_id == nuevo_user
    assert repo.rows[0].disabled_at is None


# ---------------------------------------------------------------- UnsubscribePushUseCase

@pytest.mark.asyncio
async def test_baja_propia_elimina_la_suscripcion():
    """Issue #96, criterio 1: el propietario puede eliminar su suscripcion."""
    repo = InMemoryPushRepository()
    owner = str(uuid.uuid4())
    mine = _sub(owner)
    repo.rows.append(mine)

    await UnsubscribePushUseCase(repo).execute(user_id=owner, subscription_id=mine.id)

    assert repo.rows == []


@pytest.mark.asyncio
async def test_baja_de_suscripcion_ajena_lanza_not_found_y_no_borra():
    """Issue #96, criterio 1: una suscripcion ajena se trata como inexistente (404) y no se borra."""
    repo = InMemoryPushRepository()
    ajena = _sub(str(uuid.uuid4()))
    repo.rows.append(ajena)

    with pytest.raises(EntityNotFoundException):
        await UnsubscribePushUseCase(repo).execute(user_id=str(uuid.uuid4()), subscription_id=ajena.id)

    assert repo.rows == [ajena]


@pytest.mark.asyncio
async def test_baja_de_suscripcion_inexistente_lanza_not_found():
    """Issue #96, criterio 1: un id inexistente lanza EntityNotFoundException."""
    repo = InMemoryPushRepository()

    with pytest.raises(EntityNotFoundException):
        await UnsubscribePushUseCase(repo).execute(user_id=str(uuid.uuid4()), subscription_id=str(uuid.uuid4()))


# ---------------------------------------------------------------- ListPushSubscriptionsUseCase

@pytest.mark.asyncio
async def test_listado_devuelve_solo_las_suscripciones_del_usuario():
    """Issue #96, criterio 1: el listado excluye las suscripciones de otros usuarios."""
    repo = InMemoryPushRepository()
    owner = str(uuid.uuid4())
    mine = _sub(owner)
    mine_disabled = _sub(owner, disabled_at=datetime.now(UTC))
    repo.rows.extend([mine, mine_disabled, _sub(str(uuid.uuid4()))])

    items = await ListPushSubscriptionsUseCase(repo).execute(user_id=owner)

    assert {item.id for item in items} == {mine.id, mine_disabled.id}


# ---------------------------------------------------------------- SendTestPushUseCase

@pytest.mark.asyncio
async def test_envio_sin_suscripciones_devuelve_cero_y_no_envia():
    """Issue #96, criterio 1: sin suscripciones activas el envio de prueba no llama al emisor."""
    repo = InMemoryPushRepository()
    sender = RecordingPushSender()

    result = await SendTestPushUseCase(repo, sender).execute(user_id=str(uuid.uuid4()))

    assert result == {"sent": 0, "failed": 0}
    assert sender.calls == []


@pytest.mark.asyncio
async def test_envio_usa_solo_suscripciones_activas_del_usuario_con_el_payload_fijo():
    """Issue #96, criterio 1: se envia solo a las activas del usuario, con el payload de prueba."""
    repo = InMemoryPushRepository()
    owner = str(uuid.uuid4())
    activa = _sub(owner)
    deshabilitada = _sub(owner, disabled_at=datetime.now(UTC))
    ajena = _sub(str(uuid.uuid4()))
    repo.rows.extend([activa, deshabilitada, ajena])
    sender = RecordingPushSender()

    result = await SendTestPushUseCase(repo, sender).execute(user_id=owner)

    assert result == {"sent": 1, "failed": 0}
    assert sender.calls == [(activa.endpoint, TEST_PAYLOAD)]


@pytest.mark.asyncio
async def test_envio_correcto_marca_last_success_at():
    """Issue #96, criterio 1: un envio correcto registra mark_success con un instante UTC."""
    repo = InMemoryPushRepository()
    owner = str(uuid.uuid4())
    activa = _sub(owner)
    repo.rows.append(activa)

    await SendTestPushUseCase(repo, RecordingPushSender()).execute(user_id=owner)

    assert len(repo.successes) == 1
    sub_id, at = repo.successes[0]
    assert sub_id == activa.id
    assert at.utcoffset().total_seconds() == 0
    assert repo.disabled == []


@pytest.mark.asyncio
async def test_gone_deshabilita_la_suscripcion_y_cuenta_como_fallido():
    """Issue #96, criterio 1: PushSubscriptionGoneError marca mark_disabled y suma un fallido."""
    repo = InMemoryPushRepository()
    owner = str(uuid.uuid4())
    gone = _sub(owner)
    repo.rows.append(gone)
    sender = RecordingPushSender({gone.endpoint: PushSubscriptionGoneError("410")})

    result = await SendTestPushUseCase(repo, sender).execute(user_id=owner)

    assert result == {"sent": 0, "failed": 1}
    assert [sub_id for sub_id, _ in repo.disabled] == [gone.id]
    assert repo.successes == []


@pytest.mark.asyncio
async def test_error_de_envio_cuenta_como_fallido_sin_deshabilitar():
    """Issue #96, criterio 1: PushSendError suma un fallido sin deshabilitar ni marcar exito."""
    repo = InMemoryPushRepository()
    owner = str(uuid.uuid4())
    roto = _sub(owner)
    repo.rows.append(roto)
    sender = RecordingPushSender({roto.endpoint: PushSendError("500")})

    result = await SendTestPushUseCase(repo, sender).execute(user_id=owner)

    assert result == {"sent": 0, "failed": 1}
    assert repo.disabled == []
    assert repo.successes == []


@pytest.mark.asyncio
async def test_mezcla_de_resultados_cuenta_enviados_y_fallidos():
    """Issue #96, criterio 1: con un exito, un 410 y un error, el resultado es sent=1 y failed=2."""
    repo = InMemoryPushRepository()
    owner = str(uuid.uuid4())
    ok, gone, roto = _sub(owner), _sub(owner), _sub(owner)
    repo.rows.extend([ok, gone, roto])
    sender = RecordingPushSender(
        {gone.endpoint: PushSubscriptionGoneError("410"), roto.endpoint: PushSendError("500")}
    )

    result = await SendTestPushUseCase(repo, sender).execute(user_id=owner)

    assert result == {"sent": 1, "failed": 2}
    assert [sub_id for sub_id, _ in repo.successes] == [ok.id]
    assert [sub_id for sub_id, _ in repo.disabled] == [gone.id]
