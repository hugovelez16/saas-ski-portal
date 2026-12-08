"""Fabricas de dependencias de altas de empresa (issue #98): suscripciones por defecto a modulos."""

from database import get_db
from fastapi import Depends
from src.module.infrastructure.default_module_subscriber import SqlAlchemyDefaultModuleSubscriber


def get_default_module_subscriber(db=Depends(get_db)) -> SqlAlchemyDefaultModuleSubscriber:
    return SqlAlchemyDefaultModuleSubscriber(db)
