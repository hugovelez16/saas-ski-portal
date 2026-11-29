"""Tests de backend/scripts/migrate_con_backup.sh: backup previo a Alembic por entorno (#189).

Stubs bash de pg_dump, pg_restore y alembic van delante de PATH y registran
sus argumentos en un log compartido (linea "<prog> ARGS: ...").
"""

import os
import re
import secrets
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "migrate_con_backup.sh"
REV_ACTUAL = "abc123def456"
REV_HEAD = "fed987cba654"
STUBS = {
    "alembic": """#!/usr/bin/env bash
echo "alembic ARGS: $*" >> "$STUB_LOG"
echo "INFO  [alembic.runtime.migration] Context impl PostgresqlImpl."
case "$1" in
  current) [ -n "$STUB_ALEMBIC_CURRENT" ] && echo "$STUB_ALEMBIC_CURRENT" ;;
  heads) [ -n "$STUB_ALEMBIC_HEADS" ] && echo "$STUB_ALEMBIC_HEADS" ;;
  upgrade) exit "${STUB_UPGRADE_RC:-0}" ;;
esac
exit 0
""",
    "pg_dump": """#!/usr/bin/env bash
echo "pg_dump ARGS: $*" >> "$STUB_LOG"
echo "pg_dump ENV PGPASSWORD=$PGPASSWORD" >> "$STUB_LOG"
salida=""; previo=""
for arg in "$@"; do [ "$previo" = "-f" ] && salida="$arg"; previo="$arg"; done
[ -n "$salida" ] && echo "PGDMP-stub" > "$salida"
exit "${STUB_DUMP_RC:-0}"
""",
    "pg_restore": """#!/usr/bin/env bash
echo "pg_restore ARGS: $*" >> "$STUB_LOG"
exit "${STUB_RESTORE_RC:-0}"
""",
}
PATRON_DUMP = r"{env}-saas_ski_vesotel-\d{{8}}-\d{{6}}-rev-{rev}\.dump"


class Escenario:
    """Directorio temporal con stubs, destinos de backup y ejecucion del script."""

    def __init__(self, raiz: Path, password: str):
        self.password = password
        self.log = raiz / "stub.log"
        self.backups = raiz / "backups"
        self.tmp_dump = raiz / "tmpdump"
        self.bin_dir = raiz / "bin"
        self.bin_dir.mkdir()
        for nombre, cuerpo in STUBS.items():
            (self.bin_dir / nombre).write_text(cuerpo, encoding="utf-8")
            (self.bin_dir / nombre).chmod(0o755)

    def ejecutar(self, deploy_env="prod", current=f"{REV_ACTUAL} (head)", heads=f"{REV_HEAD} (head)",
                 upgrade_rc=0, dump_rc=0, restore_rc=0, **extra_env):
        env = {
            "PATH": f"{self.bin_dir}:{os.environ['PATH']}", "DEPLOY_ENV": deploy_env,
            "POSTGRES_HOST": "db.test", "POSTGRES_PORT": "5432", "POSTGRES_USER": "ski",
            "POSTGRES_PASSWORD": self.password, "POSTGRES_DB": "saas_ski_vesotel",
            "BACKUP_HOST_DIR": "/srv/backups/ski", "BACKUP_MOUNT": str(self.backups),
            "TMP_DUMP_DIR": str(self.tmp_dump), "ALEMBIC_CMD": str(self.bin_dir / "alembic"),
            "STUB_LOG": str(self.log), "STUB_ALEMBIC_CURRENT": current, "STUB_ALEMBIC_HEADS": heads,
            "STUB_UPGRADE_RC": str(upgrade_rc), "STUB_DUMP_RC": str(dump_rc),
            "STUB_RESTORE_RC": str(restore_rc), **extra_env,
        }
        return subprocess.run(["bash", str(SCRIPT)], env=env, cwd=self.log.parent,
                              capture_output=True, text=True, timeout=60)

    def lineas(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def llamadas(self, prog):
        prefijo = f"{prog} ARGS: "
        return [linea[len(prefijo):] for linea in self.lineas() if linea.startswith(prefijo)]

    def indice(self, prefijo):
        return next((i for i, linea in enumerate(self.lineas()) if linea.startswith(prefijo)), -1)

    def upgrade_llamado(self):
        return any(arg.startswith("upgrade") for arg in self.llamadas("alembic"))

    def artefactos(self):
        raices = [d for d in (self.backups, self.tmp_dump) if d.exists()]
        return sorted(p for d in raices for p in d.rglob("*") if p.is_file() and p.suffix in (".dump", ".partial"))

    def unico_dump(self):
        dumps = self.artefactos()
        assert len(dumps) == 1, dumps
        return dumps[0]


@pytest.fixture
def password():
    return secrets.token_urlsafe(16)


@pytest.fixture
def escenario(tmp_path, password):
    return Escenario(tmp_path, password)


# Contrato, punto (1): sin pendientes no hay dump ni restore; upgrade head y exit 0.
def test_sin_pendientes_no_vuelca_ni_restaura_y_ejecuta_upgrade(escenario):
    res = escenario.ejecutar(current=f"{REV_ACTUAL} (head)", heads=f"{REV_ACTUAL} (head)")

    assert res.returncode == 0, res.stderr
    assert escenario.llamadas("pg_dump") == []
    assert escenario.llamadas("pg_restore") == []
    assert "upgrade head" in escenario.llamadas("alembic")
    assert escenario.artefactos() == []


# Contrato, punto (2): base nueva (current vacio) genera dump rev-base en formato -Fc.
def test_base_nueva_vuelca_con_revision_base_en_prod(escenario):
    res = escenario.ejecutar(deploy_env="prod", current="")

    assert res.returncode == 0, res.stderr
    assert re.fullmatch(PATRON_DUMP.format(env="prod", rev="base"), escenario.unico_dump().name)
    assert "-Fc" in escenario.llamadas("pg_dump")[0].split()


# Contrato, punto (2) prod: dump en $BACKUP_MOUNT/pre-migrate; pg_restore --list sobre el .partial antes de migrar.
def test_prod_con_pendientes_vuelca_a_pre_migrate_y_verifica_antes_de_migrar(escenario):
    res = escenario.ejecutar(deploy_env="prod")

    assert res.returncode == 0, res.stderr
    dump = escenario.unico_dump()
    assert dump.parent == escenario.backups / "pre-migrate"
    assert re.fullmatch(PATRON_DUMP.format(env="prod", rev=REV_ACTUAL), dump.name)
    assert dump.stat().st_size > 0
    restore = escenario.llamadas("pg_restore")
    assert len(restore) == 1 and restore[0].startswith("--list ") and restore[0].endswith(".dump.partial")
    assert 0 <= escenario.indice("pg_restore ARGS") < escenario.indice("alembic ARGS: upgrade")


# Contrato, punto (2) dev: dump en $TMP_DUMP_DIR, nunca en BACKUP_MOUNT.
def test_dev_con_pendientes_vuelca_a_tmp_dump_dir(escenario):
    # upgrade_rc=1 para conservar el dump y poder inspeccionar su ruta
    res = escenario.ejecutar(deploy_env="dev", upgrade_rc=1)

    assert res.returncode != 0
    dump = escenario.unico_dump()
    assert dump.parent == escenario.tmp_dump
    assert re.fullmatch(PATRON_DUMP.format(env="dev", rev=REV_ACTUAL), dump.name)
    assert not (escenario.backups / "pre-migrate").exists()


# Contrato, punto (3): pg_dump falla -> exit != 0, sin upgrade y sin .partial ni .dump.
@pytest.mark.parametrize("deploy_env", ["prod", "dev"])
def test_pg_dump_falla_no_migra_y_no_deja_ficheros(escenario, deploy_env):
    res = escenario.ejecutar(deploy_env=deploy_env, dump_rc=1)

    assert res.returncode != 0
    assert len(escenario.llamadas("pg_dump")) == 1
    assert not escenario.upgrade_llamado()
    assert escenario.artefactos() == []


# Contrato, punto (4): pg_restore --list falla -> exit != 0, sin upgrade y sin fichero.
@pytest.mark.parametrize("deploy_env", ["prod", "dev"])
def test_pg_restore_list_falla_no_migra_ni_deja_fichero(escenario, deploy_env):
    res = escenario.ejecutar(deploy_env=deploy_env, restore_rc=1)

    assert res.returncode != 0
    assert any(arg.startswith("--list ") for arg in escenario.llamadas("pg_restore"))
    assert not escenario.upgrade_llamado()
    assert escenario.artefactos() == []


# Contrato, punto (5): migracion OK -> prod conserva el .dump; dev lo borra.
@pytest.mark.parametrize("deploy_env, conservado", [("prod", True), ("dev", False)])
def test_migracion_ok_conserva_dump_solo_en_prod(escenario, deploy_env, conservado):
    res = escenario.ejecutar(deploy_env=deploy_env)

    assert res.returncode == 0, res.stderr
    assert escenario.upgrade_llamado()
    assert (len(escenario.artefactos()) == 1) == conservado


# Contrato, punto (6): migracion falla -> exit != 0 y el .dump se conserva en ambos entornos.
@pytest.mark.parametrize("deploy_env", ["prod", "dev"])
def test_upgrade_falla_conserva_dump_en_ambos_entornos(escenario, deploy_env):
    res = escenario.ejecutar(deploy_env=deploy_env, upgrade_rc=1)

    assert res.returncode != 0
    dump = escenario.unico_dump()
    assert re.fullmatch(PATRON_DUMP.format(env=deploy_env, rev=REV_ACTUAL), dump.name)


# Contrato, punto (7): la contrasena va por PGPASSWORD, nunca en argumentos ni en la salida.
def test_password_va_por_pgpassword_y_no_en_argumentos(escenario, password):
    res = escenario.ejecutar(deploy_env="prod")

    assert res.returncode == 0, res.stderr
    assert [ln for ln in escenario.lineas() if ln.startswith("pg_dump ENV ")] == [f"pg_dump ENV PGPASSWORD={password}"]
    args = escenario.llamadas("pg_dump") + escenario.llamadas("pg_restore") + escenario.llamadas("alembic")
    assert all(password not in arg for arg in args)
    assert password not in res.stdout + res.stderr


# Contrato: DEPLOY_ENV solo admite prod o dev; otro valor o vacio -> exit 1 sin tocar nada.
@pytest.mark.parametrize("valor", ["staging", ""])
def test_deploy_env_invalido_sale_1_sin_tocar_nada(escenario, valor):
    res = escenario.ejecutar(deploy_env=valor)

    assert res.returncode == 1
    assert escenario.llamadas("pg_dump") == []
    assert escenario.llamadas("alembic") == []
    assert escenario.artefactos() == []


# Contrato: prod con BACKUP_HOST_DIR vacia -> exit 1 antes de volcar y sin migrar.
def test_prod_sin_backup_host_dir_sale_1_antes_de_volcar(escenario):
    res = escenario.ejecutar(deploy_env="prod", BACKUP_HOST_DIR="")

    assert res.returncode == 1
    assert escenario.llamadas("pg_dump") == []
    assert not escenario.upgrade_llamado()
    assert escenario.artefactos() == []
