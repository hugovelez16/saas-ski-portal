import { expect, test, type Page } from "@playwright/test";

// Issue #762: safe areas y overscroll fuera del shell movil. Con muesca (top) y barra
// de inicio (bottom) el primer contenido visible no puede quedar bajo el area no segura.

const SAFE_TOP = 47;
const SAFE_BOTTOM = 34;

// La sesion real va por cookies HttpOnly: aqui se mockea toda la API (`/api/v2/*`).
async function mockApi(page: Page) {
    await page.route("**/api/**", async (route) => {
        const url = new URL(route.request().url());
        const path = url.pathname.replace(/^\/api/, "");
        if (path === "/v2/me") {
            return route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "No autenticado" }) });
        }
        return route.fulfill({ status: 200, contentType: "application/json", body: "{}" });
    });
}

// Emula un dispositivo con muesca y barra de inicio. Debe llamarse antes de goto.
async function emularAreaSegura(page: Page) {
    const cdp = await page.context().newCDPSession(page);
    await cdp.send("Emulation.setSafeAreaInsetsOverride", { insets: { top: SAFE_TOP, bottom: SAFE_BOTTOM } });
}

test.beforeEach(async ({ page }) => {
    await mockApi(page);
});

// Rutas con el shell de autenticacion: la tarjeta no puede quedar bajo la muesca.
const AUTH_ROUTES = [
    { name: "login", path: "/login" },
    { name: "registro", path: "/register" },
    { name: "recuperar contrasena", path: "/forgot-password" },
    { name: "restablecer contrasena", path: "/reset-password?token=x" },
    { name: "verificar correo", path: "/verify-email?token=x" },
    { name: "aceptar invitacion", path: "/invitations/accept?token=x" },
];

for (const route of AUTH_ROUTES) {
    // #762: auth-content aplica padding con safe-area-inset-top; la tarjeta queda por debajo de la muesca.
    test(`la tarjeta queda por debajo de la muesca en ${route.name}`, async ({ page }) => {
        await emularAreaSegura(page);
        await page.goto(route.path);
        await page.waitForLoadState("networkidle");

        const shell = page.locator('[data-testid="auth-shell"]');
        const card = page.locator('[data-testid="auth-card"]');
        await expect(card).toBeVisible();

        await shell.evaluate((el) => {
            el.scrollTop = 0;
        });
        await page.evaluate(() => window.scrollTo(0, 0));

        const box = await card.boundingBox();
        expect(box).not.toBeNull();
        expect(box!.y).toBeGreaterThanOrEqual(SAFE_TOP);
    });
}

// #762: la pagina legal deja el contenido del header por debajo de la muesca.
test("el header legal queda por debajo de la muesca en /privacidad", async ({ page }) => {
    await emularAreaSegura(page);
    await page.goto("/privacidad");
    await page.waitForLoadState("networkidle");

    await page.evaluate(() => window.scrollTo(0, 0));

    const headerLink = page.locator("header a[href='/']").first();
    await expect(headerLink).toBeVisible();
    const box = await headerLink.boundingBox();
    expect(box).not.toBeNull();
    expect(box!.y).toBeGreaterThanOrEqual(SAFE_TOP);
});

// #762: el splash de /home usa las clases de safe area; su contenedor raiz tiene el padding del area segura.
test("el splash de /home tiene padding superior e inferior del area segura", async ({ page }) => {
    // /v2/me sin responder: la sesion queda cargando y el splash sigue en pantalla.
    await page.route("**/api/v2/me", () => {
        // Sin respuesta a proposito.
    });
    await emularAreaSegura(page);
    await page.goto("/home");

    const status = page.getByRole("status");
    await expect(status).toBeVisible();

    const paddings = await status.locator("xpath=..").evaluate((el) => {
        const style = window.getComputedStyle(el);
        return { top: style.paddingTop, bottom: style.paddingBottom };
    });
    expect(paddings.top).toBe(`${SAFE_TOP}px`);
    expect(paddings.bottom).toBe(`${SAFE_BOTTOM}px`);
});
