"""La imagen del backend lleva todos los documentos de la lista cerrada del asistente (#620).

`scripts/empaquetar_conocimiento.sh` los copia a `backend/knowledge/` antes de construir la imagen. El test
lo ejecuta sobre una copia de `docs/` en `tmp_path`, asi no toca el `backend/knowledge` del repo.
"""

import shutil
import subprocess
from pathlib import Path

from src.assistant.infrastructure.markdown_knowledge import ARCHIVOS_DOMINIO, ARCHIVOS_RAIZ

RAIZ_REPO = Path(__file__).resolve().parents[3]
SCRIPT = "scripts/empaquetar_conocimiento.sh"


def test_el_empaquetado_copia_toda_la_lista_cerrada(tmp_path):
    shutil.copytree(RAIZ_REPO / "docs", tmp_path / "docs")
    (tmp_path / "scripts").mkdir()
    shutil.copy(RAIZ_REPO / SCRIPT, tmp_path / SCRIPT)

    subprocess.run(["bash", str(tmp_path / SCRIPT)], check=True, capture_output=True)

    destino = tmp_path / "backend" / "knowledge"
    faltan = [nombre for nombre in (*ARCHIVOS_DOMINIO, *ARCHIVOS_RAIZ) if not (destino / nombre).is_file()]
    assert not faltan, f"documentos del asistente que no llegan a la imagen: {faltan}"
