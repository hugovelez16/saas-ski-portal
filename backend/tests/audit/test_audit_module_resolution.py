"""
`backend/src/audit/` no debe tapar `backend/audit.py` (ADR-0006, #239).

`pytest.ini` y el `Dockerfile` ponen `src` en la ruta de importacion. Si
`src/audit/` fuese un paquete normal (con `__init__.py`), `import audit` lo
encontraria antes que `backend/audit.py` cuando `src` va primero. Como paquete
de espacio de nombres, un modulo normal siempre gana.
"""

import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]


def test_src_audit_is_namespace_package():
    assert not (BACKEND / "src" / "audit" / "__init__.py").exists()


def test_import_audit_resolves_backend_module_with_src_first():
    code = (
        "import sys; sys.path[:0] = ['src', '.']\n"
        "import src.company.application.use_cases.create_company\n"
        "import audit\n"
        "print(audit.__file__)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, check=False
    )

    assert result.returncode == 0, result.stderr
    assert Path(result.stdout.strip()) == BACKEND / "audit.py"
