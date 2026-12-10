import { expect, test, type Page } from "@playwright/test";

// Issue #368: a 390 px, un userAgent largo (200 caracteres sin espacios) de un dispositivo
// suscrito no debe desbordar /profile, y el boton de borrar sigue siendo tactil (>= 44 px).
// La sesion real va por cookies HttpOnly: aqui se mockea toda la API (`/api/v2/*`).

const COMPANY_ID = "00000000-0000-4000-8000-000000000001";
const USER_ID = "00000000-0000-4000-8000-000000000002";
const SUBSCRIPTION_ID = "00000000-0000-4000-8000-000000000003";
const NOW = "2026-01-01T00:00:00Z";
const USER_AGENT_LARGO = "A".repeat(200);

const me = {
    id: USER_ID,
    email: "worker@example.com",
    first_name: "Ana",
    last_name: "Prueba",
    role: "user",
    is_active: true,
    is_manager: false,
    is_active_worker: true,
    must_change_password: false,
    is_2fa_enabled: false,
    is_impersonated: false,
    is_platform_admin: false,
    active_company_id: COMPANY_ID,
    active_role: "worker",
    view_as: null,
    is_read_only_view: false,
    created_at: NOW,
};

const company = {
    id: COMPANY_ID,
    name: "Escuela Autonoma",
    is_active: true,
    is_managed: false,
    tax_config: {},
    worklog_definitions: {},
    settings: { default_is_gross: false },
    platform_settings: {},
    created_at: NOW,
    updated_at: NOW,
};

const suscripciones = [
    {
        id: SUBSCRIPTION_ID,
        user_agent: USER_AGENT_LARGO,
        created_at: NOW,
        last_success_at: null,
        disabled_at: null,
    },
];

async function mockApi(page: Page) {
    await page.route("**/api/**", async (route) => {
        const url = new URL(route.request().url());
        const path = url.pathname.replace(/^\/api/, "");
        const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });

        if (path === "/v2/me") return json(me);
        if (path === "/v2/me/companies") return json([{ id: COMPANY_ID, name: company.name, role: "worker" }]);
        if (path === "/v2/modules/me") return json([]);
        if (path === `/v2/companies/${COMPANY_ID}`) return json(company);
        if (path === `/v2/companies/${COMPANY_ID}/settings`) return json({ id: COMPANY_ID, name: company.name, settings: company.settings });
        if (path === "/v2/push/subscriptions" && route.request().method() === "GET") return json(suscripciones);
        if (path === "/v2/push/vapid-public-key") return json({ public_key: crypto.randomUUID() });
        // Resto de lecturas (permisos, tarifas, preferencias push...): sin datos.
        if (route.request().method() === "GET") return json([]);
        return json({});
    });
}

test.beforeEach(async ({ page }, testInfo) => {
    // Solo el proyecto vertical de 390 x 844 (ver playwright.config.ts).
    test.skip(testInfo.project.name !== "movil-vertical", "viewport de 390 px solo en movil-vertical");
    // El tutorial de bienvenida se abre solo la primera vez y taparia la pantalla.
    await page.addInitScript((key) => window.localStorage.setItem(key, "1"), `tutorial-seen:${USER_ID}`);
    await mockApi(page);
});

test("perfil a 390 px: el userAgent largo no desborda y el boton de borrar es tactil", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/profile");
    await page.waitForLoadState("networkidle");

    await expect(page.getByText(USER_AGENT_LARGO)).toBeAttached();

    const VIEWPORT = 390;

    // El shell recorta con overflow-x-hidden, asi que documentElement.scrollWidth por si solo no
    // detecta el desborde: se comprueba tambien el scrollWidth de `main` (incluye lo recortado)
    // y la geometria real de la tarjeta y del boton.
    const sinDesborde = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
    expect(sinDesborde).toBe(true);
    const main = page.locator("main").first();
    const mainAncho = await main.evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth }));
    expect(mainAncho.scroll).toBeLessThanOrEqual(mainAncho.client);

    const tarjeta = page
        .getByText("Notificaciones", { exact: true })
        .locator("xpath=ancestor::div[contains(@class,'rounded-lg') and contains(@class,'border')][1]");
    await expect(tarjeta).toBeVisible();
    const cajaTarjeta = await tarjeta.boundingBox();
    expect(cajaTarjeta).not.toBeNull();
    expect(cajaTarjeta!.width).toBeLessThanOrEqual(VIEWPORT);
    expect(cajaTarjeta!.x + cajaTarjeta!.width).toBeLessThanOrEqual(VIEWPORT);

    const boton = page.getByRole("button", { name: "Eliminar dispositivo" });
    await expect(boton).toBeVisible();
    const caja = await boton.boundingBox();
    expect(caja).not.toBeNull();
    expect(caja!.x + caja!.width).toBeLessThanOrEqual(VIEWPORT);
    expect(caja!.width).toBeGreaterThanOrEqual(44);
    expect(caja!.height).toBeGreaterThanOrEqual(44);

    await page.screenshot({ path: "e2e/screenshots/movil-vertical-perfil-dispositivos.png", fullPage: false });
});
