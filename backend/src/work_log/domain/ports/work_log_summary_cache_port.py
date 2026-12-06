"""
Puerto de cache del resumen de turnos (#232). Sincrono, como la cache Redis actual.

El contrato permite que las operaciones lancen excepciones: el caso de uso las captura y registra,
de modo que un fallo de la cache nunca rompe la respuesta.
"""

from abc import ABC, abstractmethod


class WorkLogSummaryCachePort(ABC):
    @abstractmethod
    def get(self, key: str) -> str | None:
        """Valor cacheado o None si no existe."""

    @abstractmethod
    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        """Guarda el valor con caducidad en segundos."""
