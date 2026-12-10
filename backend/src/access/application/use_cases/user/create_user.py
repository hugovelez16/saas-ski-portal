"""Caso de uso: alta de usuario por el administrador de plataforma, con membresia opcional en una empresa."""

import secrets
from typing import Any, Optional

from src.access.domain.entities.user import User
from src.access.domain.ports.security_ports import PasswordHasherPort, UserMailerPort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.membership.domain.entities.company_member import CompanyRole
from src.shared.domain.domain_exceptions import BadRequestException


class CreateUserUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        hasher: PasswordHasherPort,
        mailer: UserMailerPort,
        check_limit_use_case: Any,
        add_member_use_case: Any,
    ):
        self.user_repo = user_repo
        self.hasher = hasher
        self.mailer = mailer
        self.check_limit_use_case = check_limit_use_case
        self.add_member_use_case = add_member_use_case

    async def execute(
        self,
        *,
        actor_id: str,
        email: str,
        first_name: Optional[str],
        last_name: Optional[str],
        company_id: Optional[str],
        send_email: bool,
        confirm_over_limit: bool = False,
    ) -> User:
        """Orden: duplicado, limite del plan (con confirmacion si se supera), alta sin commit si hay empresa, membresia (confirma usuario, auditoria y membresia), correo de bienvenida. Si la membresia falla se revierte el alta."""
        if await self.user_repo.get_by_email(email) is not None:
            raise BadRequestException("Email already registered")

        if company_id:
            await self.check_limit_use_case.execute(
                company_id=company_id,
                target_role=CompanyRole.WORKER,
                confirm_over_limit=confirm_over_limit,
            )

        unusable_password = secrets.token_urlsafe(32)
        created = await self.user_repo.add(
            email=email,
            first_name=first_name,
            last_name=last_name,
            hashed_password=self.hasher.hash(unusable_password),
            must_change_password=True,
            commit=not company_id,
        )

        if company_id:
            try:
                await self.add_member_use_case.execute(
                    actor_id=actor_id,
                    company_id=company_id,
                    email=created.email,
                    confirm_over_limit=confirm_over_limit,
                )
            except Exception:
                await self.user_repo.rollback()
                raise

        if send_email:
            await self.mailer.send_welcome(email)

        return created
