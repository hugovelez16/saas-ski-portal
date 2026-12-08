"""Alta de suscripciones por defecto para empresas nuevas (adaptador de `DefaultModuleSubscriberPort`, issue #98).

Solo se suscriben los modulos de `DEFAULT_MODULE_CODES` que existen en el catalogo y estan activos. Una suscripcion
activa ya existente no se duplica (el indice unico parcial la protegeria igualmente).
"""

import uuid

import models
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.company.domain.ports.default_module_subscriber_port import DefaultModuleSubscriberPort
from src.shared.infrastructure.persistence.transaction import commit_or_rollback

DEFAULT_MODULE_CODES = ("push_notifications",)


class SqlAlchemyDefaultModuleSubscriber(DefaultModuleSubscriberPort):
    def __init__(self, db: Session, code_names: tuple[str, ...] = DEFAULT_MODULE_CODES):
        self.db = db
        self.code_names = code_names

    async def subscribe_company(self, company_id: str) -> None:
        cid = uuid.UUID(str(company_id))
        modules = (
            self.db.query(models.AppModule)
            .filter(models.AppModule.code_name.in_(self.code_names), models.AppModule.is_active.is_(True))
            .all()
        )
        for module in modules:
            exists = (
                self.db.query(models.ModuleSubscription.id)
                .filter(
                    models.ModuleSubscription.module_id == module.id,
                    models.ModuleSubscription.company_id == cid,
                    models.ModuleSubscription.status == models.SubscriptionStatus.active,
                )
                .first()
            )
            if exists is None:
                try:
                    # Savepoint: si otra peticion inserta la suscripcion entre la comprobacion y el INSERT, el
                    # indice unico parcial falla solo este INSERT y la empresa queda suscrita igualmente.
                    with self.db.begin_nested():
                        self.db.add(
                            models.ModuleSubscription(
                                id=uuid.uuid4(),
                                module_id=module.id,
                                company_id=cid,
                                status=models.SubscriptionStatus.active,
                            )
                        )
                except IntegrityError:
                    continue
        commit_or_rollback(self.db)
