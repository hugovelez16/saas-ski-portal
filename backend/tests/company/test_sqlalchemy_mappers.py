"""
Pruebas para mapeadores de persistencia SQLAlchemy (Company).
"""

from datetime import datetime

from src.company.domain.entities.company import Company
from src.company.infrastructure.company_mapper import SqlAlchemyCompanyMapper


def test_company_mapper_bidirectional():
    comp = Company(
        id="comp-123",
        name="Escuela Sierra Nevada",
        tax_config={"irpf_base": 0.15},
        settings={"timezone": "Europe/Madrid"},
        is_active=False,
        is_managed=True,
        updated_at=datetime(2026, 3, 1, 10, 30),
    )

    orm_comp = SqlAlchemyCompanyMapper.to_orm(comp)
    assert orm_comp.name == "Escuela Sierra Nevada"
    assert orm_comp.tax_config == {"irpf_base": 0.15}
    assert orm_comp.settings == {"timezone": "Europe/Madrid"}
    assert orm_comp.is_active is False
    assert orm_comp.is_managed is True
    assert orm_comp.updated_at == datetime(2026, 3, 1, 10, 30)

    domain_comp = SqlAlchemyCompanyMapper.to_domain(orm_comp)
    assert domain_comp.id == comp.id
    assert domain_comp.name == comp.name
    assert domain_comp.settings == {"timezone": "Europe/Madrid"}
    assert domain_comp.is_active is False
    assert domain_comp.is_managed is True
    assert domain_comp.updated_at == datetime(2026, 3, 1, 10, 30)
