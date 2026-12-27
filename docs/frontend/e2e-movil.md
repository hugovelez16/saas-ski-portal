# Pruebas e2e del shell movil

Pruebas con Playwright (`frontend/e2e/mobile-shell.spec.ts`) que abren el frontend en dos viewports moviles y comprueban la barra de navegacion inferior:

- `movil-vertical` (390x844): `nav[aria-label="Navegación principal"]` visible.
- `movil-horizontal` (844x390): la barra es visible y compacta (issue #562, telefono horizontal tactil).

Las pruebas mockean la API (`page.route` sobre `/api/**`) con un usuario worker activo de una empresa autonoma. No necesitan backend ni credenciales: solo el frontend.

## Ejecucion

Desde `frontend/`:

```bash
npx playwright install chromium   # una vez por maquina
./bin/dev                         # desde la raiz: levanta el stack (o `npm run dev` en frontend/)
npm run test:e2e
```

- `E2E_BASE_URL` fija la URL del frontend (por defecto `http://localhost:3000`). Con el stack de `./bin/dev` usa el puerto del gateway, por ejemplo `E2E_BASE_URL=http://localhost:8080`.
- Si hay un servidor en esa URL se reutiliza; si no, Playwright lanza `npm run dev`.
- Las capturas (dashboard, calendario, lista y hoja "Más") se guardan en `frontend/e2e/screenshots/<proyecto>-<pantalla>.png`. Junto con `e2e/.results/` y `playwright-report/` estan ignoradas por git.
- `frontend/e2e/dashboard-worker-movil.spec.ts` (issue #302) captura el dashboard movil de un worker en empresa autonoma (`movil-vertical-dashboard-autonoma.png`, `movil-vertical-detalle-autonoma.png`) y gestionada (`movil-vertical-dashboard-gestionada.png`); solo corre en `movil-vertical`.
- `frontend/e2e/navegacion-y-hojas-movil.spec.ts` (issue #532) comprueba el boton de volver, las paginas legales, el cierre de la hoja "Más" (deslizar, X y pulsar fuera) y, en `movil-vertical`, el paso 2FA y el alta de turno con el viewport reducido por el teclado. El viewport reducido aproxima el teclado virtual; el comportamiento real se comprueba en un dispositivo.

## CI

No forma parte del job obligatorio de CI: exige un navegador instalado y un servidor levantado. Vitest excluye `e2e/**`.
