# Contexto access (acceso y autenticacion)

Responsabilidad: usuarios (`users`), sesiones de refresh (`user_sessions`),
verificacion de correo, login, 2FA TOTP, restablecimiento de contrasena, JWT y
lista negra, cambio de empresa activa (`switch-scope`), suplantacion de solo
lectura por el PA, perfil propio y administracion de usuarios por el PA.

Estructura: `application/use_cases/auth/` (sesion, token, 2FA, alta publica,
suplantacion) y `application/use_cases/user/` (perfil, alta y edicion de
usuarios, contrasena); `domain/` (entidades `User`, `UserSession`,
`EmailVerificationToken`, `platform_admin_invariants`); `infrastructure/`
(repositorios y mapper SQLAlchemy) e `infrastructure/security/` (JWT, TOTP,
reset, hasher, correo).

## Reglas

- `R-ACC` (`docs/dominio/acceso.md`): entre otras R-ACC-04, R-ACC-07 a
  R-ACC-11, R-ACC-30 a R-ACC-32, R-ACC-37 a R-ACC-42, R-ACC-50 a R-ACC-52,
  R-ACC-65, R-ACC-67, R-ACC-75 a R-ACC-77, R-ACC-82 a R-ACC-89,
  R-ACC-126, R-ACC-127.
- `R-AUD-22`, `R-AUD-23`, `R-AUD-24`, `R-AUD-29`, `R-AUD-30`, `R-AUD-42`,
  `R-AUD-43` (eventos que emite).
- `R-MEM-23` (alta publica con invitacion pendiente, en `register_user`).

## Puertos

- Expone: `UserRepositoryPort`, `UserSessionRepositoryPort`,
  `UserSessionAdminPort` (consulta y cierre por el PA, #745),
  `EmailVerificationRepositoryPort`, `TokenServicePort`, `TokenBlacklistPort`,
  `TotpServicePort`, `ResetTokenPort`, `DevAuthPort`, `PasswordHasherPort`,
  `UserMailerPort`, `EmailVerificationMailerPort`, `TwoFactorFailureStorePort`,
  `PublicRegistrationNotifierPort` (aviso al PA tras un alta publica, #469; adaptador
  `infrastructure/public_registration_notifier.py`, que delega en el caso de uso de push),
  `RegistrationAbuseSignalPort` (avisos al PA por abuso del registro publico, #470: `disposable_blocked`,
  `rate_limited`, `verification_failed`; nunca lanza; adaptador `infrastructure/registration_abuse_signal.py`,
  que delega en `NotifyRegistrationAbuseUseCase` de push).
- Consume de otros contextos: `CompanyRepositoryPort` y `Company` (company),
  `CompanyMemberRepositoryPort` y `CompanyMember` (membership), `AuditLogPort`
  (audit), excepciones y `commit_or_rollback` (shared).
- Dependencias directas entre contextos (se documentan, no se corrigen aqui):
  `auth/register_user` importa las piezas de `company/application/use_cases/autonomous_company.py`
  (empresa y membresia autonomas); `user/get_my_profile` importa
  `get_user_membership_flags` de membership.

## Endpoints

- `/api/v2/auth/*`: register, verify-email, resend-verification, dev-status,
  dev-login, token, verify-2fa, refresh-token, logout, 2fa/*, sessions,
  forgot-password, reset-password, switch-scope, stop-impersonation
  (`backend/routers/v2/auth.py`).
- `/api/v2/me` y `/api/v2/me/change-password` (`backend/routers/v2/me.py`),
  `/api/v2/users/{user_id}` (`backend/routers/v2/users.py`).
- `/api/v2/admin/users*` y `/api/v2/admin/impersonate/{user_id}`
  (`backend/routers/v2/admin/users.py`).
- Inyeccion: `backend/routers/v2/auth_deps.py` y `backend/routers/v2/deps.py`.

## Tests

```bash
cd backend && pytest tests/access/
```
