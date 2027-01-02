import { expect, test, type Page } from "@playwright/test";

// Issue #565: pantallas de autenticacion en movil. Con el teclado virtual el
// viewport visual se reduce; el campo enfocado debe seguir visible y la pagina
// debe poder desplazarse hasta el final.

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

test.beforeEach(async ({ page }) => {
    await mockApi(page);
});

// Rutas con el shell de autenticacion visible en cualquier viewport movil.
const AUTH_ROUTES = [
    { name: "login", path: "/login" },
    { name: "registro", path: "/register" },
    { name: "recuperar contrasena", path: "/forgot-password" },
    { name: "restablecer contrasena", path: "/reset-password?token=x" },
    { name: "verificar correo", path: "/verify-email?token=x" },
];

for (const route of AUTH_ROUTES) {
    // #565: el shell de autenticacion se muestra en movil.
    test(`shell de autenticacion visible en ${route.name}`, async ({ page }) => {
        await page.goto(route.path);
        await expect(page.locator('[data-testid="auth-shell"]')).toBeVisible();
    });
}

// Rutas con formulario: el teclado virtual reduce el viewport a 420 px de alto.
const FORM_ROUTES = [
    { name: "login", path: "/login" },
    { name: "registro", path: "/register" },
    { name: "recuperar contrasena", path: "/forgot-password" },
    { name: "restablecer contrasena", path: "/reset-password?token=x" },
];

for (const route of FORM_ROUTES) {
    // #565: con teclado abierto el ultimo campo queda visible y se puede llegar al final.
    test(`teclado abierto: ultimo campo visible y scroll hasta el final en ${route.name}`, async ({ page }) => {
        // Se carga a altura completa y despues se reduce: asi el hook detecta el teclado.
        await page.setViewportSize({ width: 390, height: 844 });
        await page.goto(route.path);
        await page.waitForLoadState("networkidle");

        const shell = page.locator('[data-testid="auth-shell"]');
        await expect(shell).toBeVisible();

        const lastInput = shell.locator("input").last();
        await lastInput.focus();
        await page.setViewportSize({ width: 390, height: 420 });
        await expect(shell.getByAltText("Logo de Vesotel")).toHaveClass(/h-10/);
        await expect(lastInput).toBeInViewport();

        // #631: el scroll lo tiene el contenedor [data-testid="auth-shell"], no window.
        // Al ir al final del contenedor avanza su scrollTop y el documento no se mueve.
        const scrollInfo = await shell.evaluate((el) => {
            el.scrollTop = el.scrollHeight;
            return {
                scrollTop: el.scrollTop,
                maxScroll: el.scrollHeight - el.clientHeight,
                windowScrollY: window.scrollY,
            };
        });
        expect(scrollInfo.maxScroll).toBeGreaterThan(0);
        expect(scrollInfo.scrollTop).toBeGreaterThan(0);
        expect(scrollInfo.scrollTop).toBeGreaterThanOrEqual(scrollInfo.maxScroll - 1);
        expect(scrollInfo.windowScrollY).toBe(0);

        // El boton de envio del formulario debe seguir alcanzable con el teclado abierto.
        await expect(shell.locator('button[type="submit"]')).toBeInViewport();
    });
}

// Issue #757: la flecha Volver de las pantallas de autenticacion. Sin historial propio lleva a /login;
// en /login no hay flecha Volver (es la raiz del flujo).
test("Issue #757: en /register sin historial propio la flecha Volver lleva a /login", async ({ page }) => {
    await page.goto("/register");
    await expect(page.locator('[data-testid="auth-shell"]')).toBeVisible();

    const volver = page.getByRole("button", { name: "Volver" });
    await expect(volver).toBeVisible();
    await volver.click();

    await expect(page).toHaveURL(/\/login$/);
});

test("Issue #757: en /login no hay boton Volver", async ({ page }) => {
    await page.goto("/login");
    await expect(page.locator('[data-testid="auth-shell"]')).toBeVisible();

    await expect(page.getByRole("button", { name: "Volver" })).toHaveCount(0);
});
