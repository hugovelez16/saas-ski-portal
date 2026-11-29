"""Reparacion previa a la migracion b7e1a0d10016 (is_gross por miembro, R-TAR-05, R-TAR-07, issue #116).

OPCIONAL: la migracion b7e1a0d10016 aplica ya la misma regla R-TAR-07 (y deja la misma auditoria)
sobre los miembros mezclados que encuentre. Este script sirve para revisarlos antes de migrar
(--dry-run) o para repararlos con copia de seguridad (--apply --backup-dir).

`is_gross` pasa de cada entrada de `company_members.rates_config` a la columna
`company_members.is_gross`. Un miembro "mezclado" tiene entradas dict de `rates_config` con ambos
valores (`entry.get("is_gross") is True` toma True y False; la entrada sin clave cuenta como False).
Ese miembro no se puede migrar sin perder informacion: este script pone `is_gross` al
`companies.settings.default_is_gross` de su empresa (True solo si es el booleano True) en TODAS sus
entradas dict y deja una entrada de auditoria `member.rates_changed` por miembro.

Corre ANTES de la migracion, cuando la columna `is_gross` aun no existe: por eso no carga
`models.CompanyMember` entero; consulta solo columnas explicitas y actualiza `rates_config` con
UPDATE explicito.

Codigos de salida: 0 si no queda nada que reparar; 2 en --dry-run si hay miembros mezclados
pendientes de --apply; 1 si falla.

Uso (desde backend/): python3 -m scripts.repair_member_is_gross [--dry-run | --apply] [--backup-dir PATH]
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import audit
import database
import models
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from scripts.repair_common import (
    RepairReport,
    ensure_backup_dir,
    parse_args,
    print_report,
    write_backup,
)

TOPIC = "member_is_gross"
REASON = "Unificacion de is_gross por miembro (R-TAR-07, issue #116): se aplica el valor por defecto de la empresa"


def _flags_by_type(rates: dict) -> dict[str, bool]:
    return {
        str(tipo): entry.get("is_gross") is True for tipo, entry in rates.items() if isinstance(entry, dict)
    }


def run(db: Session, *, apply: bool, backup_dir: Path | None) -> RepairReport:
    report = RepairReport(topic=TOPIC)
    members_table = models.CompanyMember.__table__
    companies_table = models.Company.__table__

    defaults: dict = {}
    for company_id, settings in db.execute(select(companies_table.c.id, companies_table.c.settings)):
        defaults[company_id] = isinstance(settings, dict) and settings.get("default_is_gross") is True

    rows = db.execute(
        select(members_table.c.user_id, members_table.c.company_id, members_table.c.rates_config).order_by(
            members_table.c.company_id, members_table.c.user_id
        )
    ).all()

    pending: list[tuple] = []  # (user_id, company_id, antes, despues)
    for user_id, company_id, rates in rows:
        if not isinstance(rates, dict):
            continue
        by_type = _flags_by_type(rates)
        if len(set(by_type.values())) < 2:
            continue
        default_is_gross = defaults.get(company_id, False)
        after = copy.deepcopy(rates)
        for entry in after.values():
            if isinstance(entry, dict):
                entry["is_gross"] = default_is_gross
        report.changes.append(
            {
                "company_id": str(company_id),
                "user_id": str(user_id),
                "is_gross_por_tipo": by_type,
                "default_is_gross": default_is_gross,
            }
        )
        pending.append((user_id, company_id, rates, after))

    if not apply or not report.changes:
        return report

    directory = ensure_backup_dir(backup_dir, required=True)
    try:
        backup = [
            {**change, "rates_config_antes": before}
            for change, (_user, _company, before, _after) in zip(report.changes, pending, strict=True)
        ]
        report.backup_files.append(write_backup(directory, "member_is_gross_before", backup))
        for user_id, company_id, before, after in pending:
            db.execute(
                update(members_table)
                .where(members_table.c.user_id == user_id, members_table.c.company_id == company_id)
                .values(rates_config=after)
            )
            audit.record_audit(
                db,
                action=audit.AuditAction.MEMBER_RATES_CHANGED,
                actor_id=None,
                company_id=company_id,
                target_user_id=user_id,
                old_value={"rates_config": before},
                new_value={"rates_config": after},
                reason=REASON,
            )
        db.commit()
    except BaseException:
        db.rollback()
        raise
    return report


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    mode = "--apply" if args.apply else "--dry-run (no se escribe nada)"
    print(f"[INFO] Modo: {mode}")
    try:
        backup_dir = ensure_backup_dir(args.backup_dir, required=False) if args.apply else None
        db = database.SessionLocal()
        try:
            report = run(db, apply=args.apply, backup_dir=backup_dir)
        finally:
            db.close()
    except SystemExit as exc:
        message = exc.code if isinstance(exc.code, str) else "[ERROR] Salida anticipada."
        print(message, file=sys.stderr)
        return 1
    except Exception as exc:  # error de BD u otro: ya hubo rollback en run()
        print(f"[ERROR] La reparacion ha fallado: {type(exc).__name__}. No se han aplicado cambios.", file=sys.stderr)
        return 1
    print_report(report)
    if not args.apply and report.changes:
        # Codigo 0 significa "nada que reparar"; la migracion los repararia igualmente con la misma regla.
        print("[WARNING] Hay miembros por reparar: --apply los repara ahora; si no, lo hara la migracion. Codigo de salida: 2")
        return 2
    return report.exit_code()


if __name__ == "__main__":
    raise SystemExit(main())
