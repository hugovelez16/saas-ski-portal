"""
Entidad de dominio AppModule: modulo del catalogo de la plataforma (#229).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class AppModule:
    id: str
    code_name: str
    name: str
    description: Optional[str] = None
    is_active: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
