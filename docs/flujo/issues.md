# Issues

Toda tarea o idea vive como issue en `hugovelez16/saas-ski-portal`. Nada se
queda apuntado fuera (ni en documentos sueltos ni en worktrees sin commit).

## Plantillas (`.github/ISSUE_TEMPLATE/`)

| Plantilla | Uso |
|---|---|
| `tarea-agente.yml` | Trabajo que puede hacer un agente. Campos obligatorios: Objetivo, Contexto a leer, Reglas afectadas, Criterios de aceptacion, Fuera de alcance y Ficheros probables |
| `bug.yml` | Error: pasos, que se esperaba, que se obtuvo y entorno (local, dev o prod, con version) |
| `idea.yml` | Idea sin refinar: problema, propuesta y prioridad sugerida. Pasa por triaje antes de ir a un agente |

## Labels

| Familia | Valores |
|---|---|
| `tipo/*` | `feat`, `fix`, `docs`, `chore`, `refactor`, `test`, `perf`, `ci` |
| `area/*` | `backend`, `frontend`, `infra`, `dominio`, `flujo`, `legal`, `diseno` |
| `prioridad/*` | `alta`, `media`, `baja` |
| `modelo/*` | `opus` |
| otras | `bloqueada`, `migracion`, `listo` |

- Sin label `modelo/*`, `/issue-start` lanza el agente con Sonnet. Pon
  `modelo/opus` solo en issues que exigen criterio: dominio, auth, aislamiento
  multiempresa o arquitectura con decisiones abiertas.
- `migracion`: la issue incluye una migracion Alembic. El PR necesita
  `database-reviewer` y, si borra o altera columnas, el paso previo de
  despliegue (backup y script de reparacion).

## Estados derivados

El estado de una issue no se guarda en ningun sitio: se deduce de lo que existe
en git y en GitHub. El Project "saas-ski-portal" ya no se usa (ninguna skill ni
script lo lee ni lo escribe) y no se borra de GitHub. Su campo `Estado` se
desfasaba: el 2026-11-28 la #165 seguia "En curso" estando cerrada y bloqueo el
limite de 2 issues en curso.

| Estado | Como se deduce |
|---|---|
| Backlog | Issue abierta sin la label `listo`, sin worktree y sin PR abierto |
| Listo para agente | Issue abierta con la label `listo` (y sin worktree ni PR) |
| En curso | Issue abierta con un worktree en rama `<tipo>/<n>-...` (`git worktree list`) o con un PR abierto |
| En revision | Issue abierta con un PR abierto (`gh pr list --state open`) |
| Hecho | Issue cerrada |

Consultas:

```bash
# Issues en curso: worktrees con rama <tipo>/<n>-... y PR abiertos
git -C /home/usuario/00_datos/saas-ski-portal worktree list --porcelain \
  | sed -n 's|^branch refs/heads/[a-z]*/\([0-9]\+\)-.*|\1|p'
gh pr list --repo hugovelez16/saas-ski-portal --state open \
  --json number,headRefName --jq '.[].headRefName' \
  | sed -n 's|^[a-z]*/\([0-9]\+\)-.*|\1|p'

# Issues listas para agente
gh issue list --repo hugovelez16/saas-ski-portal --state open --label listo
```

- `listo` la pone `/issue-triage` cuando la issue cumple el criterio de abajo.
  Se quita cuando la issue vuelve a Backlog (por ejemplo, al bloquearse) y la
  quita `/issue-start` al lanzarla, porque pasa a "En curso".
- Una issue bloqueada lleva la label `bloqueada` y no lleva `listo`.
- Al cerrar la issue, el estado "Hecho" sale de que esta cerrada: no hay nada
  que mover.

## Cuando una issue esta lista para un agente

Tiene que cumplir las cuatro condiciones:

1. "Contexto a leer" tiene rutas exactas, y la seccion cuando el fichero es
   largo.
2. "Reglas afectadas" tiene IDs (`R-EMP-04`) o la seccion del documento de
   dominio (`docs/dominio/`), o "ninguna (solo docs)".
3. Los criterios de aceptacion se pueden verificar con un comando o un test.
4. "Fuera de alcance" esta relleno.
