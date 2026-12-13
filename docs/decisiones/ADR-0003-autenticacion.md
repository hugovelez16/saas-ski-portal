# ADR-0003: Autenticacion

Estado: Aceptada (2026-11-22); revisada (2026-12-11, #397): la retirada de la
cache Redis de acceso (P11) se descarta/aplaza por decision del responsable y
la cache sigue en uso.

## Contexto

El acceso a la API depende de un token y de un rol. Antes de la revision de
base el rol se cacheaba 60 s en Redis con invalidacion en cada cambio de
membresia o empresa (`backend/routers/deps.py`), y el token se discutia entre
llevar el rol o leerlo de BD (O7). La cache anade un segundo sitio donde el
rol puede estar desfasado y dos mecanismos de invalidacion que mantener.

## Decision

- JWT firmado con RS256 en cookie HttpOnly `access_token`; la cabecera
  `Authorization: Bearer` es el respaldo (R-ACC-01, R-ACC-05).
- Token minimo: solo `sub`, `cid`, `scope` y `exp`, mas `admin_user_id` al
  suplantar (O7, R-ACC-02). Si un token
  trae `role` o `is_admin`, se ignoran (R-ACC-03).
- El rol de plataforma se lee de BD en cada peticion; los hechos de acceso por
  empresa (`company_active`, `is_managed`, `membership_active`, `membership_role`)
  siguen usando la cache Redis de acceso (`backend/access_cache.py`, TTL 60 s,
  clave `access:<user>:<company>`):
  - `load_company_facts` (`backend/routers/deps.py`) la lee y escribe antes de
    consultar BD para evitar una consulta por peticion; si Redis falla o no hay
    dato se lee de BD, y no se cachean empresas inexistentes (R-ACC-21).
  - `SqlAlchemyCompanyRepository` (`backend/src/company/infrastructure/company_repository.py`,
    `save` y `delete` via `access_cache.invalidate_company`) y
    `SqlAlchemyCompanyMemberRepository` (`backend/src/membership/infrastructure/company_member_repository.py`,
    `save` y `delete` via `access_cache.invalidate_membership`) la invalidan al
    cambiar o borrar empresa o membresia, de modo que un cambio de rol o de
    estado surte efecto en la siguiente peticion (R-ACC-22).
  - La retirada propuesta en P11 (2026-11-22) queda descartada/aplazada por
    decision del responsable (2026-12-11, #397): siguen vigentes R-ACC-21 y
    R-ACC-22 y R-ACC-79 pasa a retirada.
- Entrada de desarrollo (`dev-login`): solo con `ENVIRONMENT=development` y
  `DEV_LOGIN_BYPASS`; si no se cumplen las dos, el arranque aborta (P-9 de la
  tabla 4.1 del plan de empresa, historico).
- El rol de PA no lo concede ningun endpoint: solo seed o comando de servidor,
  auditado (R-ACC-65, P5).

Las reglas completas estan en [../dominio/acceso.md](../dominio/acceso.md); este
ADR no las repite.

## Consecuencias

- Evita la consulta de empresa y membresia a BD en cada peticion mientras la
  cache esta caliente (TTL 60 s); si Redis falla o no tiene el dato, se cae a BD
  con backoff de 30 s en `RedisManager` (`backend/redis_config.py`).
- Redis sigue formando parte del camino de autorizacion (cache de acceso en
  `backend/access_cache.py`, lista negra `bl_*`, reseteo y TOTP en
  `backend/auth.py`), ademas de los limites por cuenta (ADR-0011, #93), la
  cache del dashboard y los limitadores de soporte, difusion y asistente.
- Cualquier nueva escritura sobre el estado de una empresa o de una membresia
  debe mantener la invalidacion (`invalidate_company` / `invalidate_membership`)
  para evitar permisos desfasados durante el TTL de 60 s.
- R-ACC-21 y R-ACC-22 describen el comportamiento vigente y R-ACC-79 figura como
  retirada (P11 descartada/aplazada el 2026-12-11, #397).
