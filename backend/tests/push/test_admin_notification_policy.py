"""Politica de avisos al administrador de plataforma (PA), issue #467, sin BD ni servicios externos.

Cubre el contrato de dominio: payloads fijos de los 10 kinds, sustitucion de {n}, prioridades P1/P2/P3,
categorias, horas de silencio y reglas de canal (push y correo) segun las preferencias del PA.

Los modulos nuevos se importan dentro de cada helper para que cada test falle por separado mientras no exista
la implementacion.
"""

import uuid

import pytest

P1 = "P1"
P2 = "P2"
P3 = "P3"

PAYLOADS = {
    "pa_support_report_created": (
        "Nuevo reporte de soporte",
        "Se ha registrado un nuevo reporte de soporte en la plataforma.",
        "/admin/support-reports",
    ),
    "pa_user_registered": (
        "Nuevo registro publico",
        "Se ha registrado un nuevo usuario con empresa autonoma.",
        "/admin/users",
    ),
    "pa_register_disposable_blocked": (
        "Bloqueo de registro desechable",
        "Se han rechazado {n} intentos de registro o reenvio con dominio desechable en los ultimos 15 minutos.",
        "/admin/audit-logs",
    ),
    "pa_register_rate_limited": (
        "Limite de registro alcanzado",
        "Se han producido {n} bloqueos 429 por limite de registro o reenvio en los ultimos 15 minutos.",
        "/admin/audit-logs",
    ),
    "pa_verify_email_abuse": (
        "Intentos de verificacion fallidos",
        "Se han detectado {n} intentos fallidos de verificacion de correo en los ultimos 15 minutos.",
        "/admin/audit-logs",
    ),
    "pa_verification_email_failed": (
        "Fallo enviando correo de verificacion",
        "No se pudo enviar un correo de verificacion o reenvio. Revisa la configuracion SMTP.",
        "/admin/users",
    ),
    "pa_redis_unavailable": (
        "Redis no disponible",
        "El servicio Redis no responde o esta en backoff; los limitadores de registro estan cerrando con 503.",
        "/admin/notifications",
    ),
    "pa_company_push_failures": (
        "Fallos de entrega push en empresa",
        "Una empresa acumula {n} fallos de entrega push en la ultima hora.",
        "/admin/notifications",
    ),
    "pa_notification_queue_backlog": (
        "Cola de notificaciones acumulada",
        "Hay {n} avisos push pendientes por encima del retraso esperado.",
        "/admin/notifications",
    ),
    "pa_push_loop_failing": (
        "Error en bucle de notificaciones",
        "El bucle periodico de recordatorios y despachos push acumula fallos consecutivos.",
        "/admin/notifications",
    ),
}

EXPECTED_PRIORITY = {
    "pa_verification_email_failed": P1,
    "pa_redis_unavailable": P1,
    "pa_notification_queue_backlog": P1,
    "pa_push_loop_failing": P1,
    "pa_support_report_created": P2,
    "pa_company_push_failures": P2,
    "pa_user_registered": P3,
    "pa_register_disposable_blocked": P3,
    "pa_register_rate_limited": P3,
    "pa_verify_email_abuse": P3,
}

EXPECTED_CATEGORY = {
    "pa_support_report_created": "support",
    "pa_user_registered": "registrations",
    "pa_register_disposable_blocked": "registrations",
    "pa_register_rate_limited": "registrations",
    "pa_verify_email_abuse": "registrations",
    "pa_verification_email_failed": "operational",
    "pa_redis_unavailable": "operational",
    "pa_company_push_failures": "operational",
    "pa_notification_queue_backlog": "operational",
    "pa_push_loop_failing": "operational",
}

ALL_PA_KINDS = tuple(PAYLOADS)
KINDS_WITH_COUNT = (
    "pa_register_disposable_blocked",
    "pa_register_rate_limited",
    "pa_verify_email_abuse",
    "pa_company_push_failures",
    "pa_notification_queue_backlog",
)


def _policy():
    from src.push.domain import admin_notification_policy

    return admin_notification_policy


def _prefs(**overrides):
    from src.push.domain.entities.admin_notification_preferences import AdminNotificationPreferences

    return AdminNotificationPreferences(user_id=str(uuid.uuid4()), **overrides)


def _validation_error():
    from src.shared.domain.domain_exceptions import ValidationDomainException

    return ValidationDomainException


# --- Payloads fijos ---


@pytest.mark.parametrize("kind", ALL_PA_KINDS)
def test_payload_coincide_con_la_tabla_del_contrato(kind):
    """#467 seccion 1.3: title, body y url de cada kind son el texto fijo de la tabla (sin {n} sustituido)."""
    title, body, url = PAYLOADS[kind]
    count = 3 if kind in KINDS_WITH_COUNT else None

    payload = _policy().build_admin_payload(kind, count)

    assert payload["title"] == title
    assert payload["url"] == url
    assert payload["body"] == body.replace("{n}", "3")


@pytest.mark.parametrize("kind", KINDS_WITH_COUNT)
def test_count_sustituye_el_placeholder_n(kind):
    """#467 seccion 1.3: el count se escribe en el body en lugar de {n}."""
    payload = _policy().build_admin_payload(kind, 7)

    assert "7" in payload["body"]
    assert "{n}" not in payload["body"]


@pytest.mark.parametrize("kind", KINDS_WITH_COUNT)
def test_kind_con_n_exige_count(kind):
    """#467 seccion 1.3: en kinds con {n} el count es obligatorio; None o 0 -> ValidationDomainException."""
    with pytest.raises(_validation_error()):
        _policy().build_admin_payload(kind, None)
    with pytest.raises(_validation_error()):
        _policy().build_admin_payload(kind, 0)


@pytest.mark.parametrize("kind", KINDS_WITH_COUNT)
def test_count_negativo_en_kind_con_n_es_invalido(kind):
    """#467 seccion 1.3: count debe ser entero >= 1; un valor negativo se rechaza."""
    with pytest.raises(_validation_error()):
        _policy().build_admin_payload(kind, -1)


def test_pa_user_registered_con_count_nulo_o_uno_usa_el_body_normal():
    """#467 seccion 1.3: user_registered con count None o 1 devuelve el body normal de la tabla."""
    policy = _policy()
    normal = PAYLOADS["pa_user_registered"][1]

    assert policy.build_admin_payload("pa_user_registered")["body"] == normal
    assert policy.build_admin_payload("pa_user_registered", 1)["body"] == normal


def test_pa_user_registered_con_dos_o_mas_usa_el_resumen():
    """#467 seccion 1.3: user_registered con count >= 2 usa USER_REGISTERED_SUMMARY_BODY; title y url no cambian."""
    payload = _policy().build_admin_payload("pa_user_registered", 2)

    assert payload["body"] == "Se han registrado 2 nuevos usuarios en la ultima hora."
    assert payload["title"] == PAYLOADS["pa_user_registered"][0]
    assert payload["url"] == PAYLOADS["pa_user_registered"][2]


def test_count_se_ignora_en_kinds_sin_placeholder():
    """#467 seccion 1.3: en kinds sin {n} (salvo user_registered) el count no altera el body."""
    payload = _policy().build_admin_payload("pa_support_report_created", 5)

    assert payload["body"] == PAYLOADS["pa_support_report_created"][1]


@pytest.mark.parametrize("kind", ["work_log_assigned", "broadcast", "", "pa_inventado"])
def test_kind_fuera_de_pa_kinds_es_invalido(kind):
    """#467 seccion 1.3: un kind desconocido o de empresa no tiene payload de plataforma: ValidationDomainException."""
    with pytest.raises(_validation_error()):
        _policy().build_admin_payload(kind, 1)


@pytest.mark.parametrize("kind", ALL_PA_KINDS)
def test_payload_no_contiene_llaves_tras_construirse(kind):
    """#467 seccion 1.3: el resultado solo contiene texto fijo y el numero; ningun campo conserva '{'."""
    payload = _policy().build_admin_payload(kind, 2)

    assert set(payload) == {"title", "body", "url"}
    assert all("{" not in value and "}" not in value for value in payload.values())


def test_build_admin_payload_devuelve_copia_y_no_altera_la_tabla():
    """#467 seccion 1.3: modificar el resultado no cambia la tabla de payloads del modulo."""
    policy = _policy()
    payload = policy.build_admin_payload("pa_support_report_created")
    payload["title"] = "alterado"

    assert policy.build_admin_payload("pa_support_report_created")["title"] == PAYLOADS["pa_support_report_created"][0]


# --- Kinds, prioridades y categorias ---


def test_pa_kinds_tiene_los_diez_kinds_y_no_se_mezcla_con_kinds():
    """#467 seccion 1.1: PA_KINDS tiene 10 kinds unicos, caben en String(40) y no entran en KINDS de empresa."""
    from src.push.domain.entities import notification_event as entity

    assert len(entity.PA_KINDS) == 10
    assert set(entity.PA_KINDS) == set(ALL_PA_KINDS)
    assert len(set(entity.PA_KINDS)) == 10
    assert all(len(kind) <= 40 for kind in entity.PA_KINDS)
    assert set(entity.PA_KINDS).isdisjoint(entity.KINDS)


def test_constantes_de_kind_tienen_el_valor_del_contrato():
    """#467 seccion 1.1: valores literales de las constantes PA (son parte del contrato con la BD)."""
    from src.push.domain.entities import notification_event as entity

    assert entity.KIND_PA_SUPPORT_REPORT_CREATED == "pa_support_report_created"
    assert entity.KIND_PA_PUSH_LOOP_FAILING == "pa_push_loop_failing"
    assert entity.KIND_PA_NOTIFICATION_QUEUE_BACKLOG == "pa_notification_queue_backlog"


@pytest.mark.parametrize("kind", ALL_PA_KINDS)
def test_prioridad_de_cada_kind(kind):
    """#467 seccion 1.3: P1 = fallos de infraestructura; P2 = soporte y fallos de empresa; P3 = registros."""
    assert _policy().KIND_PRIORITY[kind] == EXPECTED_PRIORITY[kind]


def test_kind_priority_cubre_exactamente_los_pa_kinds():
    """#467 seccion 1.3: KIND_PRIORITY no deja kinds sin prioridad ni anade kinds ajenos."""
    assert set(_policy().KIND_PRIORITY) == set(ALL_PA_KINDS)


@pytest.mark.parametrize("kind", ALL_PA_KINDS)
def test_categoria_de_cada_kind(kind):
    """#467 seccion 1.3: cada kind pertenece a support, registrations u operational segun la tabla."""
    assert _policy().KIND_CATEGORY[kind] == EXPECTED_CATEGORY[kind]


def test_constantes_de_categoria_y_etiqueta_del_correo():
    """#467 seccion 1.3: nombres de categoria y texto del boton del correo de PA (es parte del contrato)."""
    policy = _policy()

    assert policy.CATEGORY_SUPPORT == "support"
    assert policy.CATEGORY_REGISTRATIONS == "registrations"
    assert policy.CATEGORY_OPERATIONAL == "operational"
    assert policy.ADMIN_EMAIL_ACTION_LABEL == "Ver en el panel"


@pytest.mark.parametrize("kind", ALL_PA_KINDS)
def test_horas_de_silencio_solo_se_ignoran_en_p1(kind):
    """#467 seccion 3.2: ignores_quiet_hours es True solo para P1; P2 y P3 respetan el silencio."""
    expected = EXPECTED_PRIORITY[kind] == P1

    assert _policy().ignores_quiet_hours(kind) is expected


# --- Push permitido ---


@pytest.mark.parametrize("kind", ALL_PA_KINDS)
def test_sin_preferencias_no_hay_push(kind):
    """#467 seccion 1.3: sin fila de preferencias el push del PA esta apagado para cualquier kind."""
    assert _policy().admin_push_allowed(None, kind) is False


@pytest.mark.parametrize("kind", ALL_PA_KINDS)
def test_push_maestro_apagado_bloquea_todos_los_kinds(kind):
    """#467 seccion 1.3: con push_enabled False ningun kind se envia por push, aunque su categoria este activa."""
    prefs = _prefs(
        push_enabled=False,
        push_support_reports=True,
        push_registrations=True,
        push_operational_alerts=True,
    )

    assert _policy().admin_push_allowed(prefs, kind) is False


@pytest.mark.parametrize("kind", ALL_PA_KINDS)
def test_push_con_todas_las_categorias_activas_permite_todos(kind):
    """#467 seccion 1.3: con push_enabled y las tres categorias activas todos los kinds pasan la comprobacion."""
    prefs = _prefs(
        push_enabled=True,
        push_support_reports=True,
        push_registrations=True,
        push_operational_alerts=True,
    )

    assert _policy().admin_push_allowed(prefs, kind) is True


@pytest.mark.parametrize(
    ("flag", "category"),
    [
        ("push_support_reports", "support"),
        ("push_registrations", "registrations"),
        ("push_operational_alerts", "operational"),
    ],
)
def test_categoria_apagada_bloquea_solo_su_categoria(flag, category):
    """#467 seccion 1.3: el interruptor de categoria bloquea los kinds de esa categoria y ningun otro."""
    flags = {
        "push_support_reports": True,
        "push_registrations": True,
        "push_operational_alerts": True,
        flag: False,
    }
    prefs = _prefs(push_enabled=True, **flags)
    policy = _policy()

    for kind in ALL_PA_KINDS:
        expected = policy.KIND_CATEGORY[kind] != category
        assert policy.admin_push_allowed(prefs, kind) is expected, kind


# --- Correo ---


REGISTRATION_KINDS = [k for k in ALL_PA_KINDS if EXPECTED_CATEGORY[k] == "registrations"]


@pytest.mark.parametrize("kind", ["pa_support_report_created", *REGISTRATION_KINDS])
@pytest.mark.parametrize("push_delivered", [False, True])
def test_soporte_y_registros_nunca_mandan_correo_desde_el_despacho(kind, push_delivered):
    """#467 seccion 3.2: el correo de soporte lo envia el flujo de soporte; registros tampoco reciben correo aqui."""
    prefs = _prefs(email_support_reports=True, email_operational_alerts=True)

    assert _policy().admin_email_wanted(prefs, kind, push_delivered=push_delivered) is False


@pytest.mark.parametrize("kind", [k for k in ALL_PA_KINDS if EXPECTED_CATEGORY[k] == "operational"])
@pytest.mark.parametrize("push_delivered", [False, True])
def test_operativo_con_correo_apagado_no_manda_correo(kind, push_delivered):
    """#467 seccion 3.2: email_operational_alerts False corta el correo operativo en cualquier prioridad."""
    prefs = _prefs(email_operational_alerts=False)

    assert _policy().admin_email_wanted(prefs, kind, push_delivered=push_delivered) is False


@pytest.mark.parametrize("kind", [k for k in ALL_PA_KINDS if EXPECTED_PRIORITY[k] == P1])
@pytest.mark.parametrize("push_delivered", [False, True])
def test_p1_manda_correo_aunque_el_push_se_entregue(kind, push_delivered):
    """#467 seccion 3.2: un fallo P1 siempre tiene correo si el canal esta activo, entregue o no el push."""
    prefs = _prefs(email_operational_alerts=True)

    assert _policy().admin_email_wanted(prefs, kind, push_delivered=push_delivered) is True


P2_OPERATIONAL_KINDS = [k for k in ALL_PA_KINDS if EXPECTED_PRIORITY[k] == P2 and EXPECTED_CATEGORY[k] == "operational"]


@pytest.mark.parametrize("kind", P2_OPERATIONAL_KINDS)
def test_p2_operativo_solo_manda_correo_si_el_push_no_llego(kind):
    """#467 seccion 3.2: un fallo P2 operativo va por correo solo cuando no se entrego por push."""
    prefs = _prefs(email_operational_alerts=True)
    policy = _policy()

    assert policy.admin_email_wanted(prefs, kind, push_delivered=False) is True
    assert policy.admin_email_wanted(prefs, kind, push_delivered=True) is False


def test_sin_preferencias_los_valores_por_defecto_mandan_correo_p1():
    """#467 seccion 3.2: prefs None equivale a los valores por defecto: correo operativo activo."""
    policy = _policy()

    assert policy.admin_email_wanted(None, "pa_verification_email_failed", push_delivered=False) is True
    assert policy.admin_email_wanted(None, "pa_verification_email_failed", push_delivered=True) is True


def test_sin_preferencias_p2_operativo_sigue_la_regla_de_entrega():
    """#467 seccion 3.2: prefs None en un P2 operativo: correo solo si el push no se entrego."""
    policy = _policy()

    assert policy.admin_email_wanted(None, "pa_company_push_failures", push_delivered=False) is True
    assert policy.admin_email_wanted(None, "pa_company_push_failures", push_delivered=True) is False


def test_sin_preferencias_soporte_no_manda_correo():
    """#467 seccion 3.2: soporte nunca manda correo desde el despacho, tampoco con prefs None."""
    assert _policy().admin_email_wanted(None, "pa_support_report_created", push_delivered=False) is False
