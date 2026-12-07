# Contexto push (suscripciones Web Push)

Responsabilidad: guardar las suscripciones Web Push de cada usuario (un endpoint por navegador o
dispositivo), darlas de baja, y enviar notificaciones de prueba a las suscripciones activas
(issue #96, Web Push F1).

Estructura:

- `domain/entities/push_subscription.py`: `PushSubscription` (dataclass, ids en texto) y
  `validate_push_endpoint` (https, host de servicio permitido, sin IP).
- `domain/ports/push_subscription_repository_port.py`: `PushSubscriptionRepositoryPort`
  (`upsert`, `list_by_user`, `list_active_by_user`, `delete_owned`, `mark_success`, `mark_disabled`).
- `domain/ports/push_sender_port.py`: `PushSenderPort` (`send`), `PushSendError` y
  `PushSubscriptionGoneError` (404/410 del servicio push, subclase de `PushSendError`).
- `application/use_cases/subscribe_push.py`: `SubscribePushUseCase`.
- `application/use_cases/unsubscribe_push.py`: `UnsubscribePushUseCase`.
- `application/use_cases/list_push_subscriptions.py`: `ListPushSubscriptionsUseCase`.
- `application/use_cases/send_test_push.py`: `SendTestPushUseCase` y el payload fijo `TEST_PAYLOAD`.
- `infrastructure/push_subscription_repository.py`: `SqlAlchemyPushSubscriptionRepository`.
- `infrastructure/webpush_sender.py`: `WebPushSender` (pywebpush en un hilo con `asyncio.to_thread`).

## Reglas

- Endpoint: `https`, host exacto en `fcm.googleapis.com`, `updates.push.services.mozilla.com`,
  `web.push.apple.com`, o subdominio de `push.apple.com` / `notify.windows.com`. Las IP no se
  admiten. Fuera de estas reglas, `ValidationDomainException` (422).
- Alta repetida: el upsert es por `endpoint`. Reasigna el `user_id`, limpia `disabled_at` y
  conserva el id. Nunca se duplica la fila.
- `user_id` sale siempre del token, nunca del cuerpo de la peticion. Las suscripciones son de
  usuario, no de empresa: no se usa `require_company`.
- Baja: una suscripcion ajena o inexistente se trata como no encontrada (`EntityNotFoundException`,
  404). No se revela si el id existe.
- Listado: no expone `p256dh` ni `auth`.
- Envio de prueba: solo a las suscripciones activas del usuario, con `TEST_PAYLOAD` (sin datos
  personales). Un 404/410 deshabilita la suscripcion (`disabled_at`). Otro fallo cuenta como
  fallido sin deshabilitar. Un envio correcto registra `last_success_at`.
- Claves VAPID: `VAPID_PUBLIC_KEY` (la expone `GET /v2/push/vapid-public-key`), `VAPID_PRIVATE_KEY` y
  `VAPID_SUBJECT` (solo las lee `WebPushSender`, del entorno). La privada nunca se imprime ni se
  registra. Se generan una vez con `scripts/generate_vapid_keys.py`; rotarlas invalida las
  suscripciones existentes.

## Puertos

- Expone: `POST/GET /v2/push/subscriptions`, `DELETE /v2/push/subscriptions/{id}`,
  `POST /v2/push/test` y `GET /v2/push/vapid-public-key` (`backend/routers/v2/push.py`), con las
  dependencias de `backend/routers/v2/deps.py` (sección push).
- Consume: `commit_or_rollback` (shared), `models.PushSubscription` y `pywebpush`.
