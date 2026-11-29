"""Base de los esquemas de v2. Vive aparte para que schemas.py y member_schemas.py no se importen en ciclo."""

from pydantic import BaseModel, ConfigDict


class V2Model(BaseModel):
    model_config = ConfigDict(from_attributes=True)
