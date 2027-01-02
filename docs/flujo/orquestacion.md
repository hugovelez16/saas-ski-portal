# Orquestación: lanzar y vigilar issues

Procedimiento de la sesión principal para lanzar issues con agentes en Orca y
vigilarlas. No depende del contexto de ninguna sesión: tras un `/clear` o en una
sesión nueva basta con este documento. El detalle de Orca está en
[orca.md](orca.md) y los estados de una issue en [issues.md](issues.md).

## Cuándo se usa

Cuando la sesión principal, desde el checkout principal en `develop`, lanza
issues completas y las deja trabajando hasta el merge con la autorización
expresa de [ADR-0002](../decisiones/ADR-0002-ramas-pr-merge.md).
`/issue-start <n>` hace un lanzamiento parecido, pero su prompt no incluye esa
autorización.

## Límites

- Como máximo 2 issues en curso (con worktree o PR abierto).
- Sin "Ficheros probables" en común (salvo `CHANGELOG.md`).
- Una sola migración Alembic a la vez.
- La issue cumple los cuatro criterios de `listo` de [issues.md](issues.md).

El script no comprueba estos límites: los comprueba la sesión principal antes de
lanzar.

Los agentes lanzados siguen además las reglas de [uso de recursos](#uso-de-recursos).

## Uso de recursos

Con 2 issues a la vez en un equipo de 12 núcleos, suites y builds simultáneos lo
saturan (carga 21 el 2027-01-02, con un `next build` y la pila Docker de un
worktree levantada mientras otro agente corría tests). Cada agente cumple:

1. Ejecutar solo los tests de los ficheros que toca; la suite completa, en una
   única pasada final.
2. Nunca lanzar dos suites o un build a la vez, y anteponer `nice -n 10` a
   `npm test`, `vitest`, `pytest` y `next build`.
3. No ejecutar `npm run build` ni `next build` salvo que un criterio de
   aceptación lo exija, y solo una vez al final.
4. Si levanta la pila Docker del worktree, bajarla
   (`docker compose -f docker-compose.dev.yml down`) en cuanto termine de usarla.
5. No repetir pasadas de la misma suite sin haber cambiado código, salvo que la
   issue pida repetir ejecuciones para reproducir un fallo intermitente.

Estas reglas van en el prompt de lanzamiento (ver [Lanzar](#lanzar)).

## Lanzar

```bash
./scripts/orquestacion/lanzar-issue.sh <n> <tipo> <descripcion-con-guiones> <sonnet|opus>
```

El script comprueba que el checkout principal está en `develop`, pone `listo`,
crea el worktree con Orca, localiza la terminal del agente, verifica que recibió
el prompt, quita `listo` y comenta "En curso" en la issue. El modelo es `sonnet`
salvo que la issue tenga la label `modelo/opus`.

El prompt, con la autorización expresa, vive solo en
`scripts/orquestacion/prompt-agente.txt` (`__N__` es el número de la issue).

Si termina con `[ERROR]` después de poner `listo`, la label se queda puesta.
Mira la pantalla de la terminal antes de reintentar: el worktree puede existir
ya.

## Vigilar

Al terminar, `lanzar-issue.sh` imprime la línea `rama handle`. Añádela al
fichero de ramas activas (por defecto
`~/.local/state/saas-ski-portal/active.txt`, variable `ACTIVE_FILE`):

```text
chore/12-ejemplo term_00000000-0000-0000-0000-000000000000
```

Lanza `scripts/orquestacion/vigilar-issues.sh` con la herramienta `Monitor`
(timeout 1800000 ms). El monitor caduca a los 30 minutos: rearmarlo mientras
queden ramas. Nunca dos monitores a la vez.

Emite una línea por cambio:

| Línea | Qué hacer |
|---|---|
| `<rama>: PR #N OPEN pend=p fail=f` | Nada; con `fail` mayor que 0 lo corrige el agente |
| `<rama>: AGENTE ESPERA RESPUESTA -> ...` | Preguntar al usuario (ver abajo) |
| `<rama>: SIN AVANCE hace N min ...` | Leer la pantalla y ver si está bloqueado |
| `<rama>: PR #N MERGED` o `CLOSED` | Quitar la línea de `active.txt` y lanzar la siguiente |

El fichero se relee en cada ciclo, así que se puede editar con el monitor en
marcha.

## Menús de permiso o decisión

Solo una persona los contesta: `orca terminal send` devuelve
`agent_prompt_blocked`. La sesión principal pregunta al usuario con
`AskUserQuestion` y le pide que actúe en la terminal del agente. No se envían
bytes de teclas para saltarse el menú.

### Token de `gh` sin scope `workflow`

Un push con cambios en `.github/workflows/` falla si el token no tiene ese
scope. Lo ejecuta el usuario:

```bash
gh auth refresh -h github.com -s workflow
```

## Cerrar un worktree tras el merge

`/issue-work` archiva su propio worktree como último paso. Si no lo hizo, usa la
skill `workspace-clean`, que antes revisa lo que se perdería, o `bin/orca-archive
<ruta>` para liberar solo el stack Docker (ver "Hook de archivado" en
[orca.md](orca.md)).

Después, `develop` tiene que volver a quedar limpio en el checkout principal:
`git status -s` sin salida y `/daily-sync` para traer el merge.
