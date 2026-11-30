"""Adaptador Redis de la cache del dashboard (puerto DashboardCachePort)."""

from redis_config import logger, redis_manager

from src.work_log.domain.ports.dashboard_cache_port import DashboardCachePort


class RedisDashboardCache(DashboardCachePort):
    def invalidate_company(self, company_id: str) -> None:
        """Borra las claves `dashboard_summary:{empresa}:*`. Captura y registra cualquier error."""
        try:
            cid_str = str(company_id)
            redis_manager.delete_pattern(f"dashboard_summary:{cid_str}:*")
            logger.info(f"Invalidated dashboard summary cache for company {cid_str}")
        except Exception as e:
            logger.error(f"Error invalidating dashboard summary cache: {e}")
