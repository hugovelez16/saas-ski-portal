# Pruebas e2e del shell movil

Pruebas con Playwright (`frontend/e2e/*.spec.ts`) que abren el frontend en los dos proyectos de `frontend/playwright.config.ts`:

- `movil-vertical` (390x844).
- `movil-horizontal` (844x390, telefono horizontal tactil, issue #562).

Las pruebas mockean la API (`page.route` sobre `/api/**`). No necesitan backend ni credenciales: solo el frontend.

## Specs

"Ambos" significa que el spec no se limita a un proyecto. Algunos casos fijan su propio viewport.

| Spec | Que comprueba | Proyectos |
|---|---|---|
| `mobile-shell.spec.ts` | Barra de navegacion inferior en dashboard, calendario y lista, hoja "Más", barra compacta en horizontal (64 px como maximo), ausencia del menu de escritorio y alta de turno desde el "+" | ambos; la barra compacta solo en horizontal |
| `auth-movil.spec.ts` | Pantallas de autenticacion (#565): campo enfocado visible y scroll hasta el final con el viewport reducido; flecha Volver a `/login` (#757) | ambos |
| `aviso-push-sin-scroll-movil.spec.ts` | El aviso de push no anade scroll vertical en dashboard ni en la vista de dia del calendario, a 390x844 y 375x667 (#661) | `movil-vertical` |
| `avisos-sobre-hojas-movil.spec.ts` | Con una hoja abierta el aviso de error sale arriba, no tapa el boton de accion y tocarlo o cerrarlo no cierra la hoja (#744) | ambos |
| `dashboard-worker-movil.spec.ts` | Dashboard movil de un worker en empresa autonoma y gestionada, con capturas (#302) | `movil-vertical` |
| `dialogos-hoja-movil.spec.ts` | Por debajo de 640 px los dialogos de alta de turno y soporte son hojas inferiores; teclado simulado y cierre al tocar fuera (#644) | `movil-vertical` |
| `error-en-linea-movil.spec.ts` | El error al guardar un turno se muestra dentro de la hoja y sin aviso flotante (#758) | ambos |
| `navegacion-y-hojas-movil.spec.ts` | Boton de volver, paginas legales, cierre de la hoja "Más" (deslizar, X, pulsar fuera y atras del sistema), historial tras el alta, paso 2FA y alta de turno con el viewport reducido (#532, #743) | ambos; 2FA y alta con teclado solo en vertical |
| `profile-movil.spec.ts` | Un `userAgent` largo no desborda `/profile` y el boton de borrar dispositivo mide 44 px o mas (#368) | `movil-vertical` |
| `safe-areas-movil.spec.ts` | Fuera del shell, el contenido no queda bajo la muesca ni la barra de inicio: autenticacion, legales y `/home` (#762) | ambos |
| `seleccion-movil.spec.ts` | Sin seleccion de texto en tactil, salvo campos y `data-selectable` (#760) | ambos |
| `sin-conexion-movil.spec.ts` | Aviso "Sin conexión" y pagina `/offline` en la cache del service worker, sin scripts (#764) | ambos |
| `una-flecha-volver.spec.ts` | Una sola flecha Volver en el detalle de usuario, en el shell movil y en escritorio a 1280x800 (#756) | ambos |
| `zoom-campos-movil.spec.ts` | Los campos calculan al menos 16 px para que iOS no amplie la pagina (#742) | ambos |

El viewport reducido o el doble de `visualViewport` aproximan el teclado virtual; el comportamiento real se comprueba en un dispositivo.

## Ejecucion

Desde `frontend/`:

```bash
npx playwright install chromium   # una vez por maquina
../bin/dev                        # levanta el stack (o `npm run dev` en frontend/)
npm run test:e2e
```

- `E2E_BASE_URL` fija la URL del frontend (por defecto `http://localhost:3000`). Con el stack de `./bin/dev` usa el puerto del gateway, por ejemplo `E2E_BASE_URL=http://localhost:8080`.
- Si hay un servidor en esa URL se reutiliza; si no, Playwright lanza `npm run dev`.
- Las capturas se guardan en `frontend/e2e/screenshots/`; las de `dialogos-hoja-movil.spec.ts`, en `E2E_SHOTS_DIR` o en el directorio de resultados. `e2e/screenshots/`, `e2e/.results/` y `playwright-report/` estan ignoradas por git.

## CI

No forma parte del job obligatorio de CI: exige un navegador instalado y un servidor levantado. Vitest excluye `e2e/**`.
