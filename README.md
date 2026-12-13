# saas-ski-portal (Clases Vesotel)

Plataforma SaaS multiempresa para la gestion operativa y economica de escuelas de esqui y profesionales autonomos del sector.
Permite planificar turnos y clases en calendario, consultar el parte diario del equipo, calcular liquidaciones con tarifas, pluses y retenciones en servidor, enviar avisos Web Push y gestionar multiples escuelas desde escritorio o movil.
La arquitectura separa un backend modular en FastAPI (`backend/`), un frontend en Next.js (`frontend/`) y un gateway Nginx (`gateway/`), respaldados por PostgreSQL 16 y Redis 7.

## Probar la aplicacion

El servicio esta disponible en [https://clases.vesotel.com](https://clases.vesotel.com).
Cualquier usuario puede acceder con una cuenta gratuita mediante alta autonoma con Google o con correo electronico y contrasena.

## Levantar en local

Requisitos: `git`, Docker y Docker Compose (`docker compose`).

1. Copia la plantilla de entorno y define valores generados al momento (nunca credenciales literales) para `POSTGRES_PASSWORD`, `INITIAL_ADMIN_EMAIL` (bajo un dominio valido como `@example.com`) e `INITIAL_ADMIN_PASSWORD`:

   ```bash
   cp .env.example .env
   ```

2. Inicia los contenedores de desarrollo (`postgres`, `redis`, `backend`, `frontend` y `gateway`):

   ```bash
   ./bin/dev
   ```

3. Aplica las migraciones de base de datos y ejecuta el sembrado inicial (crea el administrador de plataforma y la empresa `Demo`):

   ```bash
   ./bin/migrate
   ./bin/seed
   ```

4. Opcionalmente, puebla la empresa `Demo` con 12 monitores, tarifas y turnos de prueba en dos meses:

   ```bash
   docker compose -f docker-compose.dev.yml run --rm backend python3 -m scripts.seed_demo_data --dry-run
   docker compose -f docker-compose.dev.yml run --rm backend python3 -m scripts.seed_demo_data
   ```

5. Abre `http://localhost:8080` (o el puerto configurado en `GATEWAY_PORT`). Para ver logs o detener el entorno:

   ```bash
   ./bin/logs
   ./bin/stop
   ```

Si quieres levantar el entorno guiado por un agente de IA, copia el prompt de [docs/operaciones/probar-en-local.md](docs/operaciones/probar-en-local.md).

## Arquitectura y stack

| Componente | Tecnologia | Responsabilidad |
|---|---|---|
| Backend API | FastAPI (Python 3.12+), SQLAlchemy 2.0, Alembic | Contextos hexagonales en `backend/src/`, API `/api/v2/`, auth JWT RS256 y calculo en servidor |
| Frontend | Next.js 16 (App Router), React 19, TypeScript, shadcn/ui, Tailwind | Interfaz web y PWA movil con calendario FullCalendar MIT y pruebas Vitest |
| Gateway | Nginx | Enrutado (`/` a frontend, `/api/` a backend), IP real (`TRUSTED_PROXIES`) y rate limit |
| Base de datos y cache | PostgreSQL 16, Redis 7 | Persistencia transaccional, auditoria, sesiones y limites de tasa |

## Documentacion

El indice completo esta en [docs/README.md](docs/README.md).

- [Resumen de producto](docs/producto/resumen-producto.md): presentacion general, capacidades, diferenciales y modelo comercial.
- [Dossier de producto](docs/producto/dossier-producto.md): inventario detallado por bloques funcionales, arquitectura y limites actuales.
- [Planes y precios](docs/planes-y-precios.md): tarifas y condiciones comerciales vigentes.
- [Probar en local](docs/operaciones/probar-en-local.md): guia de arranque local y prompt copiable para agentes de IA.
- [Datos de prueba](docs/operaciones/datos-de-prueba.md): detalle del script `scripts.seed_demo_data`.
- [Despliegue, CI/CD y tunel SSH](docs/operaciones/despliegue.md): pipelines de GitHub Actions, Komodo, migraciones con backup previo y acceso publico.
- [Gateway, IP real y rate limit](docs/operaciones/gateway-ip-real.md): configuracion de `TRUSTED_PROXIES` y zonas de tasa.
