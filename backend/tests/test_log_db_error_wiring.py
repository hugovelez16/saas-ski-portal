"""Cableado de Alembic: los errores de las migraciones no registran valores de fila.

#739, CLAUDE.md regla 9. El motor que crea migrations/env.py debe llevar hide_parameters=True y la
redaccion de errores del driver. Sin PostgreSQL: SQLite en tmp_path, en un subproceso.
"""

import os
import subprocess
import sys
from pathlib import Path

_SCRIPT_CABLEADO = """
import sqlalchemy
from alembic import command
from alembic.config import Config

import db_error_redaction

motores = []
crear = sqlalchemy.engine_from_config


def capturar(*args, **kwargs):
    motor = crear(*args, **kwargs)
    motores.append(motor)
    return motor


sqlalchemy.engine_from_config = capturar
command.current(Config("alembic.ini"))

motor = motores[-1]
print(f"HIDE={motor.hide_parameters}")
print(f"REDACT={sqlalchemy.event.contains(motor, 'handle_error', db_error_redaction._redact_db_error)}")
"""


def test_env_de_alembic_oculta_parametros_y_redacta_errores(tmp_path):
    # #739: sin esto, un fallo en una migracion registra valores de fila
    backend_dir = Path(__file__).resolve().parents[1]
    entorno = os.environ.copy()
    entorno["DATABASE_URL"] = f"sqlite:///{tmp_path / 'wiring.db'}"

    proceso = subprocess.run(
        [sys.executable, "-c", _SCRIPT_CABLEADO],
        cwd=backend_dir,
        env=entorno,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert proceso.returncode == 0, proceso.stderr
    assert "HIDE=True" in proceso.stdout.splitlines(), proceso.stdout
    assert "REDACT=True" in proceso.stdout.splitlines(), proceso.stdout
