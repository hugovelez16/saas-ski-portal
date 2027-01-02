import enum
import uuid
from datetime import UTC, datetime

from database import Base
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    String,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship, validates


def _utcnow() -> datetime:
    return datetime.now(UTC)


class UserRole(str, enum.Enum):
    admin = "admin"  # System Creator / Super Admin
    user = "user"  # Regular User


class CompanyRole(str, enum.Enum):
    admin = "admin"  # Deprecated or specific high-level company admin
    manager = "manager"  # Supervisor/Boss
    worker = "worker"  # Regular Employee


# WorkLog types are now dynamic and defined per company in JSONB

# RequestStatus was replaced by MemberStatus for company joins


class User(Base):
    """
    User Model.

    Represents a registered user in the system.
    """

    __tablename__ = "users"
    __table_args__ = (
        Index("uq_users_email_lower", text("lower(email)"), unique=True),
        UniqueConstraint("google_sub", name="uq_users_google_sub"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String, unique=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    first_name = Column(String)
    last_name = Column(String)
    role = Column(Enum(UserRole), nullable=False, default=UserRole.user, server_default="user")
    is_active = Column(Boolean, nullable=False, default=True, server_default="true")  # System Login Access

    # Auth & Security
    must_change_password = Column(Boolean, nullable=False, default=False, server_default="false")
    has_password = Column(Boolean, nullable=False, default=True, server_default="true")

    # TOTP 2FA Evolution
    is_2fa_enabled = Column(Boolean, nullable=False, default=False, server_default="false")
    otp_secret = Column(String, nullable=True)  # Cifrado con Fernet (ENCRYPTION_KEY) via auth.encrypt_secret
    email_verified_at = Column(DateTime(timezone=True), nullable=True)
    google_sub = Column(String, nullable=True)  # Identificador estable `sub` de Google (#272)

    created_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    work_logs = relationship("WorkLog", back_populates="user")
    company_memberships = relationship("CompanyMember", back_populates="user")
    sessions = relationship("UserSession", back_populates="user")

    @validates("email")
    def _normalize_email(self, _key: str, value: str | None) -> str | None:
        return value.strip().lower() if isinstance(value, str) else value


# Legacy UserDevice model removed in favor of UserSession

# MemberStatus enum removed in favor of simple is_active boolean


class Company(Base):
    __tablename__ = "companies"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(120), nullable=False)

    # SaaS Evolution: Dynamic tax/deduction configuration
    tax_config = Column(JSONB, nullable=True)
    # Structure example: { "IRPF": 0.15, "Seguridad Social": 0.0648 } (nombre libre -> tasa 0..1; {} o NULL = sin impuestos)

    # SaaS Evolution: Dynamic shift definitions
    worklog_definitions = Column(JSONB, default=dict)
    # Structure example: { "particular": { "unit": "hours", "label": "Particular", "fields": [...] } }

    is_active = Column(Boolean, default=True, server_default="true", nullable=False)
    is_managed = Column(Boolean, default=False, server_default="false", nullable=False)

    settings = Column(JSONB, default=dict)  # Global company settings
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    members = relationship(
        "CompanyMember",
        back_populates="company",
        order_by="CompanyMember.sort_order.asc(), CompanyMember.joined_at.asc()",
    )
    work_logs = relationship("WorkLog", back_populates="company")


class CompanyMember(Base):
    __tablename__ = "company_members"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), primary_key=True)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id"), primary_key=True, index=True)
    role = Column(Enum(CompanyRole), nullable=False, default=CompanyRole.worker, server_default="worker")
    is_active = Column(Boolean, nullable=False, default=True, server_default="true")
    sort_order = Column(Integer, default=1000, server_default="1000")
    # R-TAR-05: modo bruto/neto del miembro (no de cada entrada de tarifa)
    is_gross = Column(Boolean, nullable=False, default=False, server_default="false")

    # SaaS Evolution: The "Contract" - user rates for THIS specific company
    rates_config = Column(JSONB, default=dict)
    # Structure example: { "particular": { "base_rate": 25.0, "tax_overrides": {...} } }

    settings = Column(JSONB, default=dict)  # User-specific UI/Feature overrides
    joined_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    user = relationship("User", back_populates="company_memberships")
    company = relationship("Company", back_populates="members")


# UserCompanyRate was removed in favor of dynamic JSONB rates_config in CompanyMember


class WorkLog(Base):
    __tablename__ = "work_logs"
    __table_args__ = (
        Index("ix_work_logs_company_start_date", "company_id", "start_date"),
        Index("ix_work_logs_user_start_date", "user_id", "start_date"),
        Index("ix_work_logs_start_date", "start_date"),
        CheckConstraint("end_date >= start_date", name="ck_work_logs_end_date_gte_start_date"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id"), nullable=True)

    type = Column(String, nullable=False)

    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)

    start_time = Column(Time, nullable=True)
    end_time = Column(Time, nullable=True)

    duration = Column(Numeric(10, 2), nullable=True)

    net_amount = Column(Numeric(10, 2), nullable=True)
    gross_amount = Column(Numeric(10, 2), nullable=False, default=0.0, server_default="0")

    extra_data = Column(JSONB, default=dict)  # Stores dynamic extras: {"has_night": true, etc.}

    description = Column(Text, nullable=True)

    # SaaS Evolution: Historical integrity snapshot
    calculation_snapshot = Column(JSONB, nullable=True)
    # Stores a copy of rates, definitions and logic used for this calculation.

    created_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    user = relationship("User", back_populates="work_logs")
    company = relationship("Company", back_populates="work_logs")


# AccessRequest is deprecated. Admin adds users or users join companies.


class UserSession(Base):
    """
    Session Management for advanced security and remote revocation.
    """

    __tablename__ = "user_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)

    refresh_token_hash = Column(String(64), unique=True, nullable=False)
    previous_refresh_token_hash = Column(String(64), nullable=True)
    rotated_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    device_name = Column(String, nullable=True)
    ip_address = Column(String, nullable=True)

    is_active = Column(Boolean, nullable=False, default=True, server_default="true")
    last_active = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )

    user = relationship("User", back_populates="sessions")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_company_created", "company_id", "created_at"),)
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    action = Column(String, nullable=False, index=True)
    actor_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    company_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    target_user_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    old_value = Column(JSONB, nullable=True)
    new_value = Column(JSONB, nullable=True)
    reason = Column(Text, nullable=True)
    extra_data = Column(JSONB, default=dict)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )


class SubscriptionStatus(str, enum.Enum):
    active = "active"
    trial = "trial"
    cancelled = "cancelled"
    expired = "expired"


class AppModule(Base):
    """
    Catalogo de modulos/funcionalidades disponibles en la plataforma.
    Solo el Platform Admin puede crear/editar modulos.
    """

    __tablename__ = "app_modules"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code_name = Column(String, unique=True, nullable=False)  # e.g. "worker_daily_report", "reports"
    name = Column(String, nullable=False)  # Display name
    description = Column(Text, nullable=True)
    is_active = Column(
        Boolean, nullable=False, default=True, server_default="true"
    )  # Is the module available to subscribe to?

    created_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    subscriptions = relationship("ModuleSubscription", back_populates="module")


class ModuleSubscription(Base):
    """Suscripcion de una empresa a un modulo del catalogo."""

    __tablename__ = "module_subscriptions"
    __table_args__ = (
        CheckConstraint("company_id IS NOT NULL", name="ck_module_subscriptions_company_id_not_null"),
        Index(
            "uq_module_subscriptions_active_company",
            "module_id",
            "company_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    module_id = Column(UUID(as_uuid=True), ForeignKey("app_modules.id"), nullable=False)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True)

    status = Column(Enum(SubscriptionStatus), nullable=False, default=SubscriptionStatus.active)

    # Optional expiry (NULL = never expires)
    expires_at = Column(DateTime(timezone=True), nullable=True)

    notes = Column(Text, nullable=True)  # Admin notes (e.g. "Regalo promo", "Pago Stripe #123")

    created_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    module = relationship("AppModule", back_populates="subscriptions")
    company = relationship("Company")


class CompanyInvitation(Base):
    """Invitacion de un solo uso por correo electronico para unirse a una empresa como miembro."""

    __tablename__ = "company_invitations"
    __table_args__ = (
        Index("ix_company_invitations_company_id", "company_id"),
        Index(
            "uq_company_invitations_pending_company_email",
            "company_id",
            text("lower(email)"),
            unique=True,
            postgresql_where=text("accepted_at IS NULL AND cancelled_at IS NULL"),
            sqlite_where=text("accepted_at IS NULL AND cancelled_at IS NULL"),
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    email = Column(String(320), nullable=False)
    token_hash = Column(String(64), unique=True, nullable=False)
    invited_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    accepted_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    cancelled_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("CURRENT_TIMESTAMP"),
    )

    company = relationship("Company")
    invited_by = relationship("User", foreign_keys=[invited_by_user_id])
    accepted_by = relationship("User", foreign_keys=[accepted_by_user_id])

    @validates("email")
    def _normalize_email(self, _key: str, value: str | None) -> str | None:
        return value.strip().lower() if isinstance(value, str) else value


class EmailVerificationToken(Base):
    """Token de un solo uso para verificar el correo electronico tras el alta publica."""

    __tablename__ = "email_verification_tokens"
    __table_args__ = (Index("ix_email_verification_tokens_user_id", "user_id"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash = Column(String(64), unique=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )

    user = relationship("User")


class SupportReport(Base):
    """Reporte de soporte enviado desde la aplicacion: manual (usuario) o de error (issue #59)."""

    __tablename__ = "support_reports"
    __table_args__ = (
        Index("ix_support_reports_user_created", "user_id", "created_at"),
        CheckConstraint("type IN ('manual', 'error')", name="ck_support_reports_type"),
        CheckConstraint("status IN ('nuevo', 'resuelto')", name="ck_support_reports_status"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id"), nullable=True)
    type = Column(String(20), nullable=False)
    subject = Column(String(200), nullable=True)
    description = Column(Text, nullable=True)
    url = Column(String(2000), nullable=True)
    technical_detail = Column(JSONB, nullable=True)
    user_agent = Column(String(500), nullable=True)
    status = Column(String(20), nullable=False, default="nuevo", server_default=text("'nuevo'"))
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )


class PushSubscription(Base):
    """Suscripcion Web Push de un usuario: un endpoint de navegador o dispositivo (issue #96)."""

    __tablename__ = "push_subscriptions"
    __table_args__ = (
        Index("ix_push_subscriptions_user_id", "user_id"),
        UniqueConstraint("endpoint", name="uq_push_subscriptions_endpoint"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    endpoint = Column(Text, nullable=False)
    p256dh = Column(String(255), nullable=False)
    auth = Column(String(255), nullable=False)
    user_agent = Column(String(500), nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    last_success_at = Column(DateTime(timezone=True), nullable=True)
    disabled_at = Column(DateTime(timezone=True), nullable=True)


class CalendarFeedToken(Base):
    """Token del feed iCal de una membresia (issue #128). Solo se guarda el hash sha256; el token va en claro una vez."""

    __tablename__ = "calendar_feed_tokens"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "company_id", name="pk_calendar_feed_tokens"),
        UniqueConstraint("token_hash", name="uq_calendar_feed_tokens_token_hash"),
        ForeignKeyConstraint(
            ["user_id", "company_id"],
            ["company_members.user_id", "company_members.company_id"],
            name="fk_calendar_feed_tokens_member",
            ondelete="CASCADE",
        ),
    )

    user_id = Column(UUID(as_uuid=True), nullable=False)
    company_id = Column(UUID(as_uuid=True), nullable=False)
    token_hash = Column(String(64), nullable=False)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )


class CompanyPlanMonth(Base):
    """Mes natural del plan de una empresa, activo o inactivo (issue #279). `month` se guarda siempre el dia 1."""

    __tablename__ = "company_plan_months"

    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True)
    month = Column(Date, primary_key=True)
    is_active = Column(Boolean, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class CompanyMonthlyUsage(Base):
    """Pico mensual de monitores y responsables activos de una empresa (issue #280). `month` es siempre el dia 1."""

    __tablename__ = "company_monthly_usage"

    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True)
    month = Column(Date, primary_key=True)
    peak_monitors = Column(Integer, nullable=False, default=0, server_default="0")
    peak_managers = Column(Integer, nullable=False, default=0, server_default="0")
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class NotificationEvent(Base):
    """Aviso de turno (issue #97, F2 push) pendiente, enviado, fallido o descartado. Se borra a los 90 dias."""

    __tablename__ = "notification_events"
    __table_args__ = (
        Index("ix_notification_events_status_created", "status", "created_at"),
        Index("ix_notification_events_created", "created_at"),
        Index("ix_notification_events_reminder_lookup", "company_id", "target_user_id", "expires_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # NULL = aviso de plataforma para el administrador de plataforma (#467).
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True)
    kind = Column(String(40), nullable=False)
    target_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(120), nullable=False)
    body = Column(String(500), nullable=False)
    url = Column(String(200), nullable=False)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    sent_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(20), nullable=False, default="pendiente", server_default="pendiente")
    attempts = Column(Integer, nullable=False, default=0, server_default="0")
    # Issue #99: aviso aplazado por horas de silencio, y fin del aviso (inicio del turno en recordatorios).
    deliver_after = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)


class PushPreferences(Base):
    """Preferencias push de un usuario en una empresa (issue #99). Una fila por membresia; sin fila, push apagado."""

    __tablename__ = "push_preferences"
    __table_args__ = (UniqueConstraint("company_id", "user_id", name="uq_push_preferences_company_user"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    push_enabled = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    push_work_logs = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    push_broadcasts = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    quiet_hours = Column(JSONB, nullable=True)
    consent_at = Column(DateTime(timezone=True), nullable=True)
    consent_revoked_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class AdminNotificationPreferences(Base):
    """Preferencias de avisos de plataforma de un administrador de plataforma (issue #467). Una fila por usuario."""

    __tablename__ = "admin_notification_preferences"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    push_enabled = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    push_support_reports = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    push_registrations = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    push_operational_alerts = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    email_support_reports = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    email_operational_alerts = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    quiet_hours = Column(JSONB, nullable=True)
    consent_at = Column(DateTime(timezone=True), nullable=True)
    consent_revoked_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class CompanyNotificationSettings(Base):
    """Ajustes de avisos de turno de una empresa (issue #97). Sin fila, la empresa usa modo manual."""

    __tablename__ = "company_notification_settings"

    company_id = Column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True)
    mode = Column(String(20), nullable=False, default="manual", server_default="manual")
    email_fallback = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    templates = Column(JSONB, nullable=False, default=dict)
    updated_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=text("CURRENT_TIMESTAMP"),
    )
