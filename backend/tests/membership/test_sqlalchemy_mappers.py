"""
Pruebas para mapeadores de persistencia SQLAlchemy (CompanyMember).
"""

from datetime import datetime

import models
from src.membership.domain.entities.company_member import CompanyRole
from src.membership.infrastructure.company_member_mapper import SqlAlchemyCompanyMemberMapper


def test_company_member_mapper_maps_settings_and_updated_at():
    orm_member = models.CompanyMember(
        user_id="usr-1",
        company_id="comp-1",
        role=models.CompanyRole.manager,
        is_active=True,
        sort_order=1,
        rates_config={},
        settings={"view": "compact"},
        joined_at=datetime(2026, 2, 1, 8, 0),
        updated_at=datetime(2026, 3, 2, 9, 15),
    )

    domain_member = SqlAlchemyCompanyMemberMapper.to_domain(orm_member)

    assert domain_member.role == CompanyRole.MANAGER
    assert domain_member.settings == {"view": "compact"}
    assert domain_member.updated_at == datetime(2026, 3, 2, 9, 15)


# --- is_gross por miembro (R-TAR-05) ---


def test_company_member_domain_entity_defaults_is_gross_to_false():
    from src.membership.domain.entities.company_member import CompanyMember

    assert CompanyMember(user_id="u", company_id="c").is_gross is False


def test_company_member_model_has_non_nullable_is_gross_column_default_false():
    # R-TAR-05: columna boolean NOT NULL DEFAULT false
    column = models.CompanyMember.__table__.columns["is_gross"]

    assert column.nullable is False
    assert column.default.arg is False
    assert str(column.server_default.arg).lower() in ("false", "0")


def test_company_member_mapper_to_domain_maps_is_gross():
    orm_member = models.CompanyMember(
        user_id="usr-1",
        company_id="comp-1",
        role=models.CompanyRole.worker,
        is_active=True,
        rates_config={},
        is_gross=True,
    )

    assert SqlAlchemyCompanyMemberMapper.to_domain(orm_member).is_gross is True


def test_company_member_mapper_to_orm_maps_is_gross():
    from src.membership.domain.entities.company_member import CompanyMember

    domain_member = CompanyMember(user_id="usr-1", company_id="comp-1", is_gross=True)

    assert SqlAlchemyCompanyMemberMapper.to_orm(domain_member).is_gross is True
