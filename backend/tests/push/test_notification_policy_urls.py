"""URLs de los avisos push (issue #456): deben existir como pagina del frontend y pasar la validacion de ruta relativa.

Las rutas validas se comprueban contra una lista cerrada y contra los ficheros `page.tsx` reales del frontend, de
modo que un aviso no pueda volver a apuntar a una ruta inexistente (404).
"""

from pathlib import Path

from src.push.domain import notification_policy as policy

# backend/tests/push/<fichero> -> raiz del repositorio
REPO_ROOT = Path(__file__).resolve().parents[3]
FRONTEND_APP_DIR = REPO_ROOT / "frontend" / "src" / "app" / "(app)"

# Lista cerrada de rutas del frontend a las que puede apuntar un aviso (issue #456).
VALID_NOTIFICATION_ROUTES = ("/list", "/calendar", "/dashboard", "/manager/shifts", "/manager/calendar")

# Ruta que daba 404 y que ningun aviso debe volver a usar.
BROKEN_ROUTE = "/worker/work-logs"


def test_url_de_aviso_de_turno_es_list():
    # Issue #456: el aviso de turno apunta a la lista de turnos del trabajador.
    assert policy.WORK_LOG_NOTIFICATION_URL == "/list"


def test_url_de_difusion_es_dashboard():
    # Issue #456: la difusion del manager apunta al dashboard, no es alias de la URL de turno.
    assert policy.BROADCAST_URL == "/dashboard"


def test_url_de_aviso_de_turno_es_ruta_valida_del_frontend():
    # Issue #456: la URL del aviso de turno debe estar en la lista cerrada de rutas.
    assert policy.WORK_LOG_NOTIFICATION_URL in VALID_NOTIFICATION_ROUTES


def test_url_de_difusion_es_ruta_valida_del_frontend():
    # Issue #456: la URL de la difusion debe estar en la lista cerrada de rutas.
    assert policy.BROADCAST_URL in VALID_NOTIFICATION_ROUTES


def test_urls_de_avisos_pasan_validate_relative_url():
    # Issue #456 y validacion de ruta relativa de notification_policy: sin esquema, host ni "//".
    policy.validate_relative_url(policy.WORK_LOG_NOTIFICATION_URL)
    policy.validate_relative_url(policy.BROADCAST_URL)


def test_urls_de_avisos_tienen_pagina_en_el_frontend():
    # Issue #456: cada URL debe existir como frontend/src/app/(app)/<ruta>/page.tsx.
    for url in (policy.WORK_LOG_NOTIFICATION_URL, policy.BROADCAST_URL):
        page = FRONTEND_APP_DIR / url.lstrip("/") / "page.tsx"
        assert page.is_file(), f"No existe la pagina del frontend para {url}: {page}"


def test_worker_work_logs_no_es_url_de_ningun_aviso():
    # Issue #456: /worker/work-logs da 404 y no debe ser ni la URL de turno ni la de difusion.
    assert policy.WORK_LOG_NOTIFICATION_URL != BROKEN_ROUTE
    assert policy.BROADCAST_URL != BROKEN_ROUTE
    assert BROKEN_ROUTE not in VALID_NOTIFICATION_ROUTES
