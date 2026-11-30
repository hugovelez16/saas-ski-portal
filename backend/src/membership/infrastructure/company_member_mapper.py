"""
Mapeador de persistencia para CompanyMember entre SQLAlchemy ORM y Entidades de Dominio.
"""

import models

from src.membership.domain.entities.company_member import CompanyMember, CompanyRole


class SqlAlchemyCompanyMemberMapper:
    @staticmethod
    def to_domain(orm_member: models.CompanyMember) -> CompanyMember:
        role_str = str(orm_member.role.value if hasattr(orm_member.role, "value") else orm_member.role)
        role_enum = CompanyRole(role_str) if role_str in ("admin", "manager", "worker") else CompanyRole.WORKER
        return CompanyMember(
            user_id=str(orm_member.user_id),
            company_id=str(orm_member.company_id),
            role=role_enum,
            is_active=bool(orm_member.is_active),
            sort_order=int(orm_member.sort_order or 0),
            is_gross=bool(orm_member.is_gross),
            # Copias: el dominio no debe compartir los dict del ORM (JSONB sin deteccion de mutaciones).
            rates_config=dict(orm_member.rates_config or {}),
            joined_at=orm_member.joined_at,
            settings=dict(orm_member.settings or {}),
            updated_at=orm_member.updated_at,
        )

    @staticmethod
    def to_orm(domain_member: CompanyMember) -> models.CompanyMember:
        kwargs = {
            "user_id": domain_member.user_id,
            "company_id": domain_member.company_id,
            "role": models.CompanyRole(domain_member.role.value),
            "is_active": domain_member.is_active,
            "sort_order": domain_member.sort_order,
            "is_gross": domain_member.is_gross,
            "rates_config": domain_member.rates_config,
            "settings": domain_member.settings,
        }
        # Un None explicito sobrescribiria el default de la columna en el INSERT.
        if domain_member.joined_at is not None:
            kwargs["joined_at"] = domain_member.joined_at
        if domain_member.updated_at is not None:
            kwargs["updated_at"] = domain_member.updated_at
        return models.CompanyMember(**kwargs)
