"""
Esquema de la vista de worker del parte diario en la API v2 (#232).

DailyReportLogWorkerOut y DailyReportWorkerOut no pueden declarar ningun campo de importe
(nombre que contenga "amount", "net" o "gross"), ni en sus modelos anidados ni en el JSON schema [P-14].
"""

import typing

from pydantic import BaseModel
from routers.v2.work_log_read_schemas import DailyReportLogWorkerOut, DailyReportWorkerOut

PROHIBIDAS = ("amount", "net", "gross")


def _tipos(anotacion):
    """La anotacion y, recursivamente, sus argumentos (list[X], X | None, dict[K, V], ...)."""
    yield anotacion
    for argumento in typing.get_args(anotacion):
        yield from _tipos(argumento)


def _modelos(modelo, visto=None) -> set:
    """El modelo raiz y todos los BaseModel anidados en sus campos."""
    visto = set() if visto is None else visto
    if modelo in visto:
        return visto
    visto.add(modelo)
    for campo in modelo.model_fields.values():
        for tipo in _tipos(campo.annotation):
            if isinstance(tipo, type) and issubclass(tipo, BaseModel):
                _modelos(tipo, visto)
    return visto


def _nombres_de_propiedades(schema) -> list[str]:
    """Todas las claves que aparecen como propiedad en un JSON schema (recursivo, incluidas $defs)."""
    nombres: list[str] = []
    if isinstance(schema, dict):
        propiedades = schema.get("properties")
        if isinstance(propiedades, dict):
            nombres.extend(propiedades.keys())
        for valor in schema.values():
            nombres.extend(_nombres_de_propiedades(valor))
    elif isinstance(schema, list):
        for valor in schema:
            nombres.extend(_nombres_de_propiedades(valor))
    return nombres


def test_modelos_de_worker_no_declaran_campos_de_importe():
    # P-14 (#232): ningun campo de los modelos de worker, anidados incluidos, contiene amount, net o gross
    modelos = _modelos(DailyReportLogWorkerOut) | _modelos(DailyReportWorkerOut)

    for modelo in modelos:
        for nombre, campo in modelo.model_fields.items():
            nombres = {nombre, *(a for a in (campo.alias, campo.validation_alias) if isinstance(a, str))}
            for candidato in nombres:
                assert not any(p in candidato for p in PROHIBIDAS), f"{modelo.__name__}.{candidato}"


def test_json_schema_de_worker_no_contiene_propiedades_de_importe():
    # P-14 (#232): el JSON schema publicado de DailyReportWorkerOut tampoco expone importes
    schema = DailyReportWorkerOut.model_json_schema()

    propiedades = _nombres_de_propiedades(schema)

    assert "logs" in propiedades
    assert [p for p in propiedades if any(x in p for x in PROHIBIDAS)] == []
