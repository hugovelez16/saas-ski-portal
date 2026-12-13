# ADR-0011: Rate limit

Estado: Aceptada (2026-11-22). Limite por IP en el gateway: implementado (#61).
Limite por correo del registro publico en el backend: implementado (#201).
Limite por cuenta en `verify-2fa` y `refresh-token`: pendiente (#93, unida a
#201), reutilizando el mismo helper de Redis.

## Contexto

La autenticacion no tenia ninguna defensa contra fuerza bruta ni abuso. El plan
de empresa lo recogia como PR-22 (rate limit en el gateway). En produccion hay
proxies delante del gateway (VPS, tunel SSH, Nginx Proxy Manager), asi que sin
configuracion `$remote_addr` es el salto directo y un limite por IP seria
global.

## Decision

- Dos niveles con responsabilidades distintas:
  1. **Por IP real, en el gateway** (Nginx `limit_req`, estado 429), con zonas
     por tipo de ruta: autenticacion, registro publico, refresco de token y
     resto de `/api/`. Implementado en #61; la zona propia del registro
     publico (`register_zone`, mas estricta que la de autenticacion) en #201.
  2. **Por cuenta, en el backend con Redis**: contador de ventana fija
     (`INCR` y `EXPIRE`) detras del puerto `RateLimiterPort` y su adaptador
     `RedisRateLimiter`; al superarlo, 429 con `Retry-After`. Se aplica al
     registro publico y al reenvio de verificacion por correo normalizado
     (#201, R-ACC-90). Falta el bloqueo de `/api/v2/auth/verify-2fa` por
     usuario y el limite por usuario en `/api/v2/auth/refresh-token` (#93), que
     usaran el mismo puerto.
  3. **Redis caido**: los limites del backend se cierran, no se abren. El
     registro y el reenvio responden 503 y no crean nada (R-ACC-91). El
     backend no lleva un segundo contador por IP: el de IP es el del gateway.
- La IP real se obtiene de `X-Forwarded-For` descartando los saltos de
  confianza. Los saltos de confianza se definen con la variable de entorno
  `TRUSTED_PROXIES` del stack de despliegue; el repo no contiene IPs. Sin la
  variable no se confia en ningun proxy. Se rechazan `0.0.0.0/0` y `::/0`.
- Las tasas concretas, las rutas de cada zona y como comprobarlo tras desplegar
  estan en [../operaciones/gateway-ip-real.md](../operaciones/gateway-ip-real.md),
  no en este ADR.

## Consecuencias

- PR-22 del plan de empresa queda resuelto por #61; ya no esta aparcado.
- El limite por IP no protege una cuenta atacada desde muchas IP ni distingue
  usuarios tras un mismo NAT de escuela. Para eso existe el nivel por cuenta.
- Redis se queda en el stack para los limites por cuenta ademas de la cache de
  acceso que sigue en uso (ADR-0003, #397). Si Redis cae, el registro publico deja de
  admitir altas (503) hasta que vuelva.
- Pendiente de implementar: #93 (limite por cuenta en `verify-2fa` y
  `refresh-token`).
- Las tasas de `refresh_zone` y `api_zone` son holgadas y quedan por ajustar con
  datos reales.
- Una `TRUSTED_PROXIES` mal configurada degrada el limite a global o lo hace
  eludible: se verifica con el log del gateway tras cada cambio de proxies.
