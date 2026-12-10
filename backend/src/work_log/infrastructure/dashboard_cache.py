"""Adaptador Redis de la cache del dashboard y del resumen de turnos (puertos DashboardCachePort y WorkLogSummaryCachePort)."""

from redis_config import logger, redis_manager

from src.work_log.domain.ports.dashboard_cache_port import DashboardCachePort
from src.work_log.domain.ports.work_log_summary_cache_port import WorkLogSummaryCachePort


class RedisDashboardCache(DashboardCachePort, WorkLogSummaryCachePort):
    def invalidate_company(self, company_id: str) -> None:
        """Borra las claves `dashboard_summary:{empresa}:*`. Captura y registra cualquier error."""
        try:
            cid_str = str(company_id)
            redis_manager.delete_pattern(f"dashboard_summary:{cid_str}:*")
            logger.info(f"Invalidated dashboard summary cache for company {cid_str}")
        except Exception as e:
            logger.error(f"Error invalidating dashboard summary cache: {e}")

    def get(self, key: str) -> str | None:
        """Lee la clave de Redis. Puede lanzar: el caso de uso captura el error."""
        return redis_manager.get(key)

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        """Escribe la clave con caducidad. Puede lanzar: el caso de uso captura el error."""
        redis_manager.set(key, value, ex=ttl_seconds)
