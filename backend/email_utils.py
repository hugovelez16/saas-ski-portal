import html
import logging
import os

from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType, MultipartSubtypeEnum
from pydantic import EmailStr
from src.support.domain.entities.support_report import SupportReport

logger = logging.getLogger(__name__)

conf = ConnectionConfig(
    MAIL_USERNAME=os.getenv("MAIL_USERNAME", ""),
    MAIL_PASSWORD=os.getenv("MAIL_PASSWORD", ""),
    MAIL_FROM=os.getenv("MAIL_FROM", "noreply@vesotel.com"),
    MAIL_PORT=int(os.getenv("MAIL_PORT", "587")),
    MAIL_SERVER=os.getenv("MAIL_SERVER", "smtp.gmail.com"),  # Default to a common provider or empty
    MAIL_FROM_NAME=os.getenv("MAIL_FROM_NAME", "Vesotel"),
    MAIL_STARTTLS=os.getenv("MAIL_STARTTLS", "True").lower() == "true",
    MAIL_SSL_TLS=os.getenv("MAIL_SSL_TLS", "False").lower() == "true",
    USE_CREDENTIALS=os.getenv("USE_CREDENTIALS", "True").lower() == "true",
    VALIDATE_CERTS=os.getenv("VALIDATE_CERTS", "True").lower() == "true",
)


def get_html_template(title: str, body_content: str) -> str:
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <style>
            body {{ font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px; }}
            .header {{ text-align: center; margin-bottom: 30px; }}
            .logo {{ max-width: 150px; }}
            .content {{ background: #ffffff; padding: 30px; border-radius: 8px; border: 1px solid #e5e7eb; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }}
            .code {{ font-size: 32px; font-weight: bold; letter-spacing: 5px; color: #D32F2F; text-align: center; margin: 20px 0; display: block; }}
            .footer {{ text-align: center; margin-top: 30px; font-size: 12px; color: #888; }}
            .button {{ display: inline-block; padding: 12px 24px; background-color: #D32F2F; color: white; text-decoration: none; border-radius: 4px; font-weight: bold; }}
            h1 {{ color: #1a1a1a; margin-top: 0; }}
            p {{ margin-bottom: 15px; }}
        </style>
    </head>
    <body>
        <div class="header">
            <h2 style="color: #D32F2F; font-weight: 800; font-size: 24px; margin: 0;">VESOTEL</h2>
        </div>
        <div class="content">
            <h1>{title}</h1>
            {body_content}
        </div>
        <div class="footer">
            <p>&copy; 2026 Vesotel Gestor Jornada. All rights reserved.</p>
            <p>This is an automated message, please do not reply.</p>
        </div>
    </body>
    </html>
    """


# Legacy 2FA Email removed. TOTP (Google Authenticator) is now used.


async def send_welcome_email(email: EmailStr, token: str):
    frontend_url = os.getenv("FRONTEND_URL", "https://clases.vesotel.com")
    setup_link = f"{frontend_url}/reset-password?token={token}"
    html_content = get_html_template(
        "Welcome to Vesotel",
        f"""
        <p>Hello,</p>
        <p>Welcome to <strong>Vesotel</strong>! Your account has been successfully created.</p>
        <p>Please click the button below to set up your password and access your account:</p>
        <div style="text-align: center; margin-top: 25px; margin-bottom: 25px;">
            <a href="{setup_link}" class="button" style="color: white; padding: 12px 24px; background-color: #D32F2F; text-decoration: none; border-radius: 4px; font-weight: bold; display: inline-block;">Set Up Password</a>
        </div>
        <p>Or copy and paste this link into your browser:</p>
        <p style="word-break: break-all; font-size: 0.9em; color: #666;"><a href="{setup_link}">{setup_link}</a></p>
        <p>This link will expire in 2 hours.</p>
        """,
    )

    message = MessageSchema(
        subject="Welcome to Vesotel Team", recipients=[email], body=html_content, subtype=MessageType.html
    )
    fm = FastMail(conf)
    await fm.send_message(message)


async def send_password_reset_email(email: EmailStr, token: str):
    frontend_url = os.getenv("FRONTEND_URL", "https://clases.vesotel.com")
    reset_link = f"{frontend_url}/reset-password?token={token}"
    html_content = get_html_template(
        "Reset Your Password",
        f"""
        <p>Hello,</p>
        <p>We received a request to reset your password for your <strong>Vesotel</strong> account.</p>
        <p>Please click the button below to choose a new password:</p>
        <div style="text-align: center; margin-top: 25px; margin-bottom: 25px;">
            <a href="{reset_link}" class="button" style="color: white; padding: 12px 24px; background-color: #D32F2F; text-decoration: none; border-radius: 4px; font-weight: bold; display: inline-block;">Reset Password</a>
        </div>
        <p>Or copy and paste this link into your browser:</p>
        <p style="word-break: break-all; font-size: 0.9em; color: #666;"><a href="{reset_link}">{reset_link}</a></p>
        <p>This link will expire in 2 hours.</p>
        <p>If you did not request this, you can safely ignore this email.</p>
        """,
    )

    message = MessageSchema(
        subject="Reset Your Vesotel Password", recipients=[email], body=html_content, subtype=MessageType.html
    )
    fm = FastMail(conf)
    await fm.send_message(message)


async def send_password_setup_email(email: EmailStr, token: str):
    """Envia correo con enlace de un solo uso (30 min) para crear la primera contrasena (#401)."""
    frontend_url = os.getenv("FRONTEND_URL", "https://clases.vesotel.com").rstrip("/")
    setup_link = f"{frontend_url}/reset-password?token={token}"
    safe_link = html.escape(setup_link, quote=True)
    html_content = get_html_template(
        "Crea tu contrasena",
        f"""
        <p>Hola,</p>
        <p>Has solicitado crear una contrasena propia para entrar con tu correo en <strong>Vesotel</strong>.</p>
        <p>Pulsa el siguiente boton para elegir tu contrasena:</p>
        <div style="text-align: center; margin-top: 25px; margin-bottom: 25px;">
            <a href="{safe_link}" class="button" style="color: white; padding: 12px 24px; background-color: #D32F2F; text-decoration: none; border-radius: 4px; font-weight: bold; display: inline-block;">Crear contrasena</a>
        </div>
        <p>O copia y pega este enlace de un solo uso en tu navegador:</p>
        <p style="word-break: break-all; font-size: 0.9em; color: #666;"><a href="{safe_link}">{safe_link}</a></p>
        <p>Este enlace es de un solo uso y caduca en 30 minutos.</p>
        <p>Si no lo has solicitado, puedes ignorar este correo.</p>
        """,
    )

    message = MessageSchema(
        subject="Crea tu contrasena en Vesotel",
        recipients=[email],
        body=html_content,
        subtype=MessageType.html,
    )
    fm = FastMail(conf)
    await fm.send_message(message)


async def send_company_invitation_email(
    email: EmailStr,
    *,
    company_name: str,
    inviter_name: str,
    token: str,
) -> None:
    """Envia correo con enlace de un solo uso para aceptar una invitacion de empresa (R-MEM-07)."""
    frontend_url = os.getenv("FRONTEND_URL", "https://clases.vesotel.com").rstrip("/")
    invite_link = f"{frontend_url}/invitations/accept?token={token}"
    safe_company = html.escape(company_name)
    safe_inviter = html.escape(inviter_name)
    safe_link = html.escape(invite_link, quote=True)
    subject = f"{inviter_name} te ha invitado a unirte a {company_name}"
    html_content = get_html_template(
        "Invitacion a empresa",
        f"""
        <p>Hola,</p>
        <p><strong>{safe_inviter}</strong> te ha invitado a unirte a <strong>{safe_company}</strong> en Vesotel.</p>
        <p>Pulsa el siguiente boton para revisar y aceptar la invitacion con este mismo correo:</p>
        <div style="text-align: center; margin-top: 25px; margin-bottom: 25px;">
            <a href="{safe_link}" class="button" style="color: white; padding: 12px 24px; background-color: #D32F2F; text-decoration: none; border-radius: 4px; font-weight: bold; display: inline-block;">Aceptar invitacion</a>
        </div>
        <p>O copia y pega este enlace de un solo uso en tu navegador:</p>
        <p style="word-break: break-all; font-size: 0.9em; color: #666;"><a href="{safe_link}">{safe_link}</a></p>
        <p>Este enlace caduca en 7 dias.</p>
        """,
    )

    message = MessageSchema(subject=subject, recipients=[email], body=html_content, subtype=MessageType.html)
    fm = FastMail(conf)
    await fm.send_message(message)


async def send_email_verification_email(
    email: EmailStr,
    *,
    first_name: str = "",
    token: str,
) -> None:
    """Envia correo con enlace de un solo uso (24 h) para confirmar el alta publica."""
    frontend_url = os.getenv("FRONTEND_URL", "https://clases.vesotel.com").rstrip("/")
    verify_link = f"{frontend_url}/verify-email?token={token}"
    safe_name = html.escape(first_name.strip()) if first_name and first_name.strip() else ""
    greeting = f"Hola {safe_name}," if safe_name else "Hola,"
    safe_link = html.escape(verify_link, quote=True)
    html_content = get_html_template(
        "Confirma tu correo",
        f"""
        <p>{greeting}</p>
        <p>Gracias por registrarte en <strong>Vesotel</strong>.</p>
        <p>Pulsa el siguiente boton para confirmar tu correo electronico y activar tu acceso:</p>
        <div style="text-align: center; margin-top: 25px; margin-bottom: 25px;">
            <a href="{safe_link}" class="button" style="color: white; padding: 12px 24px; background-color: #D32F2F; text-decoration: none; border-radius: 4px; font-weight: bold; display: inline-block;">Confirmar correo</a>
        </div>
        <p>O copia y pega este enlace de un solo uso en tu navegador:</p>
        <p style="word-break: break-all; font-size: 0.9em; color: #666;"><a href="{safe_link}">{safe_link}</a></p>
        <p>Este enlace caduca en 24 horas.</p>
        """,
    )

    message = MessageSchema(
        subject="Confirma tu correo en Vesotel",
        recipients=[email],
        body=html_content,
        subtype=MessageType.html,
    )
    fm = FastMail(conf)
    await fm.send_message(message)


def _esc(value) -> str:
    """Escapa cualquier valor para HTML; None se muestra vacio."""
    return html.escape("" if value is None else str(value), quote=True)


async def send_work_log_notification_email(
    recipient: str, title: str, body: str, url: str, action_label: str = "Ver turnos"
) -> None:
    """Email de respaldo de un aviso (issue #97; #467 anade la etiqueta del boton): titulo, texto y enlace a la ruta
    relativa del aviso.

    El texto es el de la plantilla; se escapa en el HTML y no contiene importes ni datos del turno.
    """
    frontend_url = os.getenv("FRONTEND_URL", "https://clases.vesotel.com")
    link = f"{frontend_url}{url}"
    html_content = get_html_template(
        _esc(title),
        f"""
        <p>{_esc(body)}</p>
        <div style="text-align: center; margin-top: 25px; margin-bottom: 25px;">
            <a href="{_esc(link)}" style="color: white; padding: 12px 24px; background-color: #D32F2F; text-decoration: none; border-radius: 4px; font-weight: bold; display: inline-block;">{_esc(action_label)}</a>
        </div>
        """,
    )
    # Sin saltos de linea: el titulo del aviso no puede inyectar cabeceras de correo.
    subject = " ".join(title.split())[:120]
    message = MessageSchema(subject=subject, recipients=[recipient], body=html_content, subtype=MessageType.html)
    await FastMail(conf).send_message(message)


async def send_support_report_email(
    report: SupportReport, reporter_email: str, recipients: list[str] | None = None
) -> None:
    """Envia el reporte de soporte (issue #59) a `recipients` o, si es None, a SUPPORT_EMAIL.

    Sin destinatarios solo registra y no falla. Todo el texto del usuario (asunto, descripcion, URL, navegador y
    detalle tecnico) se escapa en el HTML.
    """
    if recipients is None:
        support_email = os.getenv("SUPPORT_EMAIL", "").strip()
        if not support_email:
            logger.warning("SUPPORT_EMAIL no configurado: el reporte de soporte %s no se envia", report.id)
            return
        recipients = [support_email]
    if not recipients:
        logger.warning("Sin destinatarios para el reporte de soporte %s: no se envia", report.id)
        return
    kind = "Error" if report.type == "error" else "Reporte manual"
    # Sin saltos de linea: el asunto del usuario no puede inyectar cabeceras de correo.
    subject_text = " ".join((report.subject or "sin asunto").split())
    detail = report.technical_detail or {}
    detail_rows = "".join(f"<tr><td>{_esc(key)}</td><td>{_esc(value)}</td></tr>" for key, value in detail.items())
    detail_html = f"<p><strong>Detalle tecnico:</strong></p><table>{detail_rows}</table>" if detail else ""
    html_content = get_html_template(
        "Reporte de soporte",
        f"""
        <p><strong>Tipo:</strong> {_esc(report.type)}</p>
        <p><strong>Reportado por:</strong> {_esc(reporter_email)}</p>
        <p><strong>Empresa:</strong> {_esc(report.company_id)}</p>
        <p><strong>URL:</strong> {_esc(report.url)}</p>
        <p><strong>Navegador:</strong> {_esc(report.user_agent)}</p>
        <p><strong>Asunto:</strong> {_esc(report.subject)}</p>
        <p><strong>Descripcion:</strong></p>
        <p style="white-space: pre-wrap;">{_esc(report.description)}</p>
        {detail_html}
        """,
    )
    text_lines = [
        f"Tipo: {report.type}",
        f"Reportado por: {reporter_email}",
        f"Empresa: {report.company_id or '-'}",
        f"URL: {report.url or '-'}",
        f"Navegador: {report.user_agent or '-'}",
        f"Asunto: {report.subject or '-'}",
        f"Descripcion:\n{report.description or '-'}",
        *[f"{key}: {value}" for key, value in detail.items()],
    ]
    message = MessageSchema(
        subject=f"[Soporte] {kind}: {subject_text}",
        recipients=list(recipients),
        body=html_content,
        alternative_body="\n".join(text_lines),
        subtype=MessageType.html,
        multipart_subtype=MultipartSubtypeEnum.alternative,
    )
    fm = FastMail(conf)
    await fm.send_message(message)
