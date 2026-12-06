"""Deteccion de dominios de correo desechable (issue #201).

La lista es un fichero versionado (`data/disposable_domains.txt`), sin consultas externas.
"""

from functools import lru_cache
from pathlib import Path

DISPOSABLE_DOMAINS_PATH = Path(__file__).resolve().parent / "data" / "disposable_domains.txt"


@lru_cache(maxsize=1)
def _load_disposable_domains() -> frozenset[str]:
    """Carga perezosa de la lista; ignora lineas vacias y comentarios."""
    lines = DISPOSABLE_DOMAINS_PATH.read_text(encoding="utf-8").splitlines()
    return frozenset(line.strip().lower() for line in lines if line.strip() and not line.strip().startswith("#"))


def is_disposable_email(email: str) -> bool:
    """Indica si el dominio del correo, o un dominio padre, figura en la lista (sin distinguir mayusculas)."""
    domain = email.strip().lower().rsplit("@", 1)[-1].rstrip(".")
    labels = domain.split(".")
    disposable = _load_disposable_domains()
    # Candidatos desde el dominio completo hasta el de dos etiquetas; nunca el TLD solo.
    return any(".".join(labels[i:]) in disposable for i in range(len(labels) - 1))
