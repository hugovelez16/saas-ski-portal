"""Los routers v2 no importan models, crud ni sqlalchemy (ADR-0006, regla P14).

Se recorren todos los `*.py` de `backend/routers/v2/` (recursivo, incluido
`admin/`) y se comprueba el AST del fuente, sin importar los modulos. Se
detectan importaciones a cualquier nivel de anidamiento, incluidas las
dentro de funciones, y submodulos (`sqlalchemy.orm`, `from models import X`,
`import crud`).

`EXCEPCIONES` lista los pares (fichero, modulo raiz) que incumplen hoy. Solo
puede encoger: si un fichero deja de incumplir, el test de la lista falla y
hay que quitar el par.
"""

import ast
from pathlib import Path

import pytest

V2_ROOT = Path(__file__).resolve().parents[2] / "routers" / "v2"

FORBIDDEN_ROOTS = frozenset({"models", "crud", "sqlalchemy"})

# Pares (ruta relativa a routers/v2 en formato POSIX, modulo raiz prohibido).
EXCEPCIONES: dict[str, set[str]] = {
    "admin/audit_logs.py": {"models", "sqlalchemy"},
    "admin/companies.py": {"models"},
    "admin/invitations.py": {"models"},
    "admin/members.py": {"models"},
    "auth_deps.py": {"sqlalchemy"},
    "companies.py": {"models", "sqlalchemy"},
    "deps.py": {"sqlalchemy"},
    "invitations.py": {"models"},
    "me.py": {"models"},
    "members.py": {"models"},
    "modules.py": {"models", "sqlalchemy"},
    "users.py": {"models", "sqlalchemy"},
}


def _forbidden_imports(source: str, filename: str = "<memoria>") -> list[tuple[int, str, str]]:
    """Devuelve (linea, modulo importado, modulo raiz) de cada importacion prohibida."""
    tree = ast.parse(source, filename=filename)
    found: list[tuple[int, str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in FORBIDDEN_ROOTS:
                    found.append((node.lineno, alias.name, root))
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            root = module.split(".")[0]
            if root in FORBIDDEN_ROOTS:
                found.append((node.lineno, "." * node.level + module, root))
                continue
            # `from paquete import crud`: se importa el modulo prohibido como nombre.
            for alias in node.names:
                if alias.name in FORBIDDEN_ROOTS:
                    found.append((node.lineno, f"{'.' * node.level}{module}:{alias.name}", alias.name))
    return found


def _v2_files() -> list[Path]:
    return sorted(V2_ROOT.rglob("*.py"))


def _relative(path: Path) -> str:
    return path.relative_to(V2_ROOT).as_posix()


def test_v2_source_tree_is_not_empty():
    # ADR-0006 regla P14: el barrido debe cubrir ficheros reales; si no, el test pasaria en vacio.
    assert V2_ROOT.is_dir(), f"No existe {V2_ROOT}"
    assert len(_v2_files()) > 0


def test_v2_routers_do_not_import_forbidden_modules_outside_exceptions():
    # ADR-0006 regla P14: ningun fichero de routers/v2 importa models, crud ni sqlalchemy,
    # salvo los pares listados en EXCEPCIONES.
    violations: list[str] = []
    for path in _v2_files():
        rel = _relative(path)
        allowed = EXCEPCIONES.get(rel, set())
        source = path.read_text(encoding="utf-8")
        for lineno, module, root in _forbidden_imports(source, filename=str(path)):
            if root not in allowed:
                violations.append(f"{rel}:{lineno} importa '{module}' (modulo prohibido '{root}')")

    assert not violations, (
        "Importaciones prohibidas en routers/v2 fuera de EXCEPCIONES (ADR-0006 P14):\n  "
        + "\n  ".join(violations)
    )


@pytest.mark.parametrize(
    ("rel", "root"),
    [(rel, root) for rel, roots in sorted(EXCEPCIONES.items()) for root in sorted(roots)],
)
def test_exception_pair_still_violates(rel, root):
    # ADR-0006 regla P14: la lista solo encoge. Si el par ya no incumple, hay que quitarlo de EXCEPCIONES.
    path = V2_ROOT / rel
    assert path.is_file(), f"EXCEPCIONES referencia un fichero que no existe: {rel}"

    source = path.read_text(encoding="utf-8")
    roots_found = {root_name for _, _, root_name in _forbidden_imports(source, filename=str(path))}

    assert root in roots_found, (
        f"{rel} ya no importa '{root}': quitar ('{rel}', '{root}') de EXCEPCIONES (ADR-0006 P14)"
    )


@pytest.mark.parametrize(
    ("snippet", "expected_roots"),
    [
        ("import sqlalchemy\n", {"sqlalchemy"}),
        ("import sqlalchemy.orm as orm\n", {"sqlalchemy"}),
        ("from sqlalchemy.orm import Session\n", {"sqlalchemy"}),
        ("from models import Company\n", {"models"}),
        ("import crud\n", {"crud"}),
        ("import crud.companies\n", {"crud"}),
        ("from .. import crud\n", {"crud"}),
        (
            "def handler():\n"
            "    from sqlalchemy import select\n"
            "    return select\n",
            {"sqlalchemy"},
        ),
        (
            "async def handler():\n"
            "    if True:\n"
            "        import models\n",
            {"models"},
        ),
        ("from fastapi import APIRouter\nfrom ..deps import get_session\n", set()),
    ],
)
def test_detector_flags_forbidden_imports_in_memory(snippet, expected_roots):
    # ADR-0006 regla P14: la funcion de deteccion debe marcar cualquier nivel de anidamiento
    # y submodulos, y no marcar importaciones permitidas.
    found_roots = {root for _, _, root in _forbidden_imports(snippet)}
    assert found_roots == expected_roots
