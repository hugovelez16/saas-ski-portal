import { expect, test, type Page } from "@playwright/test";

// Issue #764: aviso "Sin conexion" mientras el navegador esta offline y pagina /offline
// cacheada por el service worker (sin scripts). Solo proyectos movil; la API se mockea entera.

const COMPANY_ID = "00000000-0000-4000-8000-000000000001";
const USER_ID = "00000000-0000-4000-8000-000000000002";
const NOW = "2026-01-01T00:00:00Z";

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

async function mockApi(page: Page) {
    await page.route("**/api/**", async (route) => {
        const url = new URL(route.request().url());
        const path = url.pathname.replace(/^\/api/, "");
        const method = route.request().method();
        const json = (body: unknown, status = 200) =>
            route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

        if (path === "/v2/me") return json(me);
        if (path === "/v2/me/companies") return json([{ id: COMPANY_ID, name: company.name, role: "worker" }]);
        if (path === "/v2/modules/me") return json([]);
        if (path === `/v2/companies/${COMPANY_ID}`) return json(company);
        if (path === `/v2/companies/${COMPANY_ID}/settings`) return json({ id: COMPANY_ID, name: company.name, settings: company.settings });
        // El listado exige la cabecera X-Total-Count.
        if (path === "/v2/work-logs") {
            return route.fulfill({ status: 200, contentType: "application/json", headers: { "x-total-count": "0" }, body: "[]" });
        }
        if (method === "GET") return json([]);
        return json({});
    });
}

// Lee la pagina /offline de la cache del service worker; vacio si no hay nada guardado.
async function leerPaginaOffline(page: Page): Promise<string> {
    return page.evaluate(async () => {
        const respuesta = await caches.match("/offline");
        return respuesta ? await respuesta.text() : "";
    });
}

test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith("movil-"), "solo aplica a los viewports moviles");
    await page.addInitScript((key) => window.localStorage.setItem(key, "1"), `tutorial-seen:${USER_ID}`);
    await mockApi(page);
});

test("el aviso Sin conexion aparece al perder la red y desaparece al recuperarla", async ({ page, context }) => {
    await page.goto("/dashboard");
    await page.waitForLoadState("networkidle");

    await context.setOffline(true);
    const aviso = page.getByRole("status").filter({ hasText: "Sin conexión" });
    await expect(aviso).toBeVisible();

    await context.setOffline(false);
    await expect(page.getByRole("status").filter({ hasText: "Sin conexión" })).toHaveCount(0);
});

test("el service worker guarda /offline en cache sin scripts", async ({ page }) => {
    await page.goto("/dashboard");
    await page.waitForLoadState("networkidle");
    await page.evaluate(() => navigator.serviceWorker.ready);

    await expect.poll(() => leerPaginaOffline(page)).toContain("Reintentar");
    const html = await leerPaginaOffline(page);
    expect(html).not.toContain("<script");
});
