"""Politica de rafagas de altas publicas para el aviso al PA (issue #469, seccion A). Sin I/O.

Reglas: #469 seccion A. Hasta BURST_LIMIT altas en la ventana se avisa una a una; por encima, un unico resumen
por ventana y ninguna notificacion adicional mientras el resumen de la ventana ya se haya enviado.
"""

from datetime import timedelta

import pytest
from src.push.domain.registration_burst_policy import BURST_LIMIT, BURST_WINDOW, decide_registration_notice


def test_constantes_del_limite_y_la_ventana():
    """#469 seccion A: 10 altas y ventana de 60 minutos."""
    assert BURST_LIMIT == 10
    assert BURST_WINDOW == timedelta(minutes=60)


@pytest.mark.parametrize("recent_count", [1, 5, 9, 10])
@pytest.mark.parametrize("summary_sent", [False, True])
def test_hasta_el_limite_envia_aviso_individual_sin_importar_el_resumen(recent_count, summary_sent):
    """#469 seccion A: recent_count <= 10 -> (True, None), tenga o no resumen previo."""
    assert decide_registration_notice(recent_count, summary_sent) == (True, None)


def test_alta_11_sin_resumen_previo_envia_resumen_con_el_conteo():
    """#469 seccion A: recent_count > 10 y sin resumen en la ventana -> (True, recent_count)."""
    assert decide_registration_notice(11, False) == (True, 11)


@pytest.mark.parametrize("recent_count", [11, 12, 50])
def test_rafaga_con_resumen_previo_no_envia_nada(recent_count):
    """#469 seccion A: recent_count > 10 con resumen ya enviado en la ventana -> (False, None)."""
    assert decide_registration_notice(recent_count, True) == (False, None)


def test_el_conteo_del_resumen_es_el_recibido_no_un_valor_fijo():
    """#469 seccion A: el resumen lleva el recent_count recibido (incluye el alta actual)."""
    assert decide_registration_notice(BURST_LIMIT + 1, False) == (True, BURST_LIMIT + 1)
    assert decide_registration_notice(BURST_LIMIT + 7, False) == (True, BURST_LIMIT + 7)
