# Contexto Acceso y Autenticacion (`auth`)

Responsabilidad: autenticacion, 2FA TOTP, sesiones de refresh, restablecimiento de contrasena, cambio de empresa activa (`switch-scope`) y suplantacion de solo lectura por el PA.

## Reglas

- `R-ACC-01` a `R-ACC-17`, `R-ACC-25`, `R-ACC-33` a `R-ACC-43`, `R-ACC-50` a `R-ACC-52`, `R-ACC-61`, `R-ACC-66` a `R-ACC-68`, `R-ACC-75` a `R-ACC-77`, `R-ACC-83` a `R-ACC-86`.
- `R-AUD-23`, `R-AUD-24` (`impersonation.started`, `impersonation.ended`), `R-AUD-29` (`user.registered`), `R-AUD-30` (`user.email_verified`).

## Puertos

- Consume: `TokenServicePort`, `TokenBlacklistPort`, `TotpServicePort`, `ResetTokenPort`, `DevAuthPort`, `EmailVerificationMailerPort`, `UserRepositoryPort`, `UserSessionRepositoryPort`, `CompanyRepositoryPort`, `CompanyMemberRepositoryPort`, `EmailVerificationRepositoryPort`, `PasswordHasherPort`, `UserMailerPort`, `AuditLogPort`.
- Implementaciones: `backend/src/infrastructure/security/auth_services.py`, `auth_adapters.py` y repositorios SQLAlchemy.

## Endpoints

- `/api/v2/auth/{register,verify-email,resend-verification,dev-status,dev-login,token,verify-2fa,refresh-token,logout,2fa/*,sessions*,forgot-password,reset-password,switch-scope,stop-impersonation}` (`backend/routers/v2/auth.py`).
- `/api/v2/admin/impersonate/{user_id}` (`backend/routers/v2/admin/users.py`).

## Tests

```bash
cd backend && pytest tests/application/test_auth_use_cases.py tests/application/test_register_user_use_case.py tests/application/test_scope_impersonation_use_cases.py tests/routers/v2/test_v2_auth.py tests/routers/v2/test_register.py tests/routers/test_token_scope.py
```
