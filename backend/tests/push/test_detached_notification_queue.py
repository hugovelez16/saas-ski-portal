"""Cola de despacho desacoplada de la peticion HTTP para los avisos de abuso (issue #470).

Reglas: #470 (I-04) y #469 seccion B. `DetachedNotificationQueue` programa el job con `asyncio.create_task` en lugar de
`BackgroundTasks`, porque FastAPI descarta las tareas de fondo cuando la respuesta es de error (422, 429, 400).
"""

import asyncio

from src.push.domain.ports.notification_queue_port import NotificationQueuePort
from src.push.infrastructure import background_tasks_queue
from src.push.infrastructure.background_tasks_queue import DetachedNotificationQueue


async def _wait_until(predicate, attempts: int = 100) -> None:
    for _ in range(attempts):
        if predicate():
            return
        await asyncio.sleep(0)


async def test_detached_queue_is_a_notification_queue_port():
    """#470 (I-04): implementa el puerto de cola, igual que BackgroundTasksQueue."""
    assert isinstance(DetachedNotificationQueue(), NotificationQueuePort)


async def test_detached_queue_schedules_dispatch_job_with_the_event_ids(monkeypatch):
    """#470 (I-04): enqueue programa dispatch_notifications_job con los ids de los avisos, sin esperar a la peticion."""
    calls: list[list[str]] = []

    async def _recording_job(event_ids: list[str]) -> None:
        calls.append(list(event_ids))

    monkeypatch.setattr(background_tasks_queue, "dispatch_notifications_job", _recording_job)

    DetachedNotificationQueue().enqueue(["evento-a", "evento-b"])

    assert calls == []  # programado, no ejecutado en linea
    await _wait_until(lambda: calls)
    assert calls == [["evento-a", "evento-b"]]


async def test_detached_queue_returns_before_the_job_runs(monkeypatch):
    """#470 (I-04): enqueue no espera al despacho: vuelve antes de que el job termine."""
    started = asyncio.Event()
    release = asyncio.Event()

    async def _slow_job(event_ids: list[str]) -> None:
        started.set()
        await release.wait()

    monkeypatch.setattr(background_tasks_queue, "dispatch_notifications_job", _slow_job)

    DetachedNotificationQueue().enqueue(["evento-lento"])

    await _wait_until(started.is_set)
    assert started.is_set()
    assert not release.is_set()
    release.set()


async def test_detached_queue_passes_a_copy_of_the_ids(monkeypatch):
    """#470 (I-04): el job recibe una copia de la lista; cambiarla despues no altera el encolado."""
    received: list[list[str]] = []

    async def _recording_job(event_ids: list[str]) -> None:
        received.append(event_ids)

    monkeypatch.setattr(background_tasks_queue, "dispatch_notifications_job", _recording_job)
    ids = ["evento-x"]

    DetachedNotificationQueue().enqueue(ids)
    ids.append("evento-y")

    await _wait_until(lambda: received)
    assert received == [["evento-x"]]
