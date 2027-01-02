import { expect, test, type Page } from "@playwright/test";

// Issue #758: el error al guardar un turno se muestra dentro de la hoja (role="alert") y no como
// aviso flotante. Solo proyectos movil; la API se mockea entera.

const COMPANY_ID = "00000000-0000-4000-8000-000000000001";
const USER_ID = "00000000-0000-4000-8000-000000000002";
const NOW = "2026-01-01T00:00:00Z";
const DETALLE_ERROR = "Fallo simulado al guardar";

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

// Tipo `fixed`: solo pide fecha, que viene rellena, y "Crear" envia el POST directamente.
const company = {
    id: COMPANY_ID,
    name: "Escuela Autonoma",
    is_active: true,
    is_managed: false,
    tax_config: {},
    worklog_definitions: {
        clase: { name: "Clase", unit: "fixed", is_active: true },
    },
    settings: { default_is_gross: false },
    platform_settings: {},
    created_at: NOW,
    updated_at: NOW,
};

const modules = [
    { id: "m1", code_name: "reports", name: "Informes", description: null, is_active: true, created_at: NOW, updated_at: NOW },
];

async function mockApi(page: Page) {
    await page.route("**/api/**", async (route) => {
        const url = new URL(route.request().url());
        const path = url.pathname.replace(/^\/api/, "");
        const method = route.request().method();
        const json = (body: unknown, status = 200) =>
            route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

        if (path === "/v2/me") return json(me);
        if (path === "/v2/me/companies") return json([{ id: COMPANY_ID, name: company.name, role: "worker" }]);
        if (path === "/v2/modules/me") return json(modules);
        if (path === `/v2/companies/${COMPANY_ID}`) return json(company);
        if (path === `/v2/companies/${COMPANY_ID}/settings`) return json({ id: COMPANY_ID, name: company.name, settings: company.settings });
        if (path === "/v2/work-logs" && method === "POST") return json({ detail: DETALLE_ERROR }, 500);
        // El listado exige la cabecera X-Total-Count.
        if (path === "/v2/work-logs") {
            return route.fulfill({ status: 200, contentType: "application/json", headers: { "x-total-count": "0" }, body: "[]" });
        }
        if (method === "GET") return json([]);
        return json({});
    });
}

test.beforeEach(async ({ page }, testInfo) => {
    test.skip(!testInfo.project.name.startsWith("movil-"), "solo aplica a los viewports moviles");
    await page.addInitScript((key) => window.localStorage.setItem(key, "1"), `tutorial-seen:${USER_ID}`);
    await mockApi(page);
});

test("el error al crear un turno se muestra dentro de la hoja y sin aviso flotante", async ({ page }) => {
    await page.goto("/dashboard");
    await page.waitForLoadState("networkidle");
    await page.locator('nav[aria-label="Navegación principal"]').getByRole("button", { name: "Añadir registro" }).click();
    const dialogo = page.getByRole("dialog", { name: "Añadir registro" });
    await expect(dialogo.locator("#description")).toBeVisible();
    await expect.poll(() => dialogo.evaluate((el) => el.getAnimations().length)).toBe(0);

    await dialogo.getByRole("button", { name: "Crear" }).click();

    const alerta = dialogo.getByRole("alert");
    await expect(alerta).toContainText(DETALLE_ERROR);
    await expect(alerta).toBeInViewport();
    await expect(page.locator("[data-toast-viewport] li").filter({ hasText: DETALLE_ERROR })).toHaveCount(0);
});
