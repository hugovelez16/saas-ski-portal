"""Puerto de cola de despacho de avisos (issue #97). El encolado no espera al envio."""

from abc import ABC, abstractmethod


class NotificationQueuePort(ABC):
    @abstractmethod
    def enqueue(self, event_ids: list[str]) -> None:
        """Registra el despacho de los avisos indicados y vuelve de inmediato."""
