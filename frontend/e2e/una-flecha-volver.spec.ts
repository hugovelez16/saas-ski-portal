import { expect, test, type Page } from "@playwright/test";

// Issue #756: una sola flecha "Volver" por pantalla no raiz, tambien en el detalle de usuario.
// Como navegacion-y-hojas-movil.spec.ts, la API se mockea entera (`/api/v2/*`): la sesion real va por cookies HttpOnly.
// Proyectos: movil-vertical (390x844) y movil-horizontal (844x390). El bloque de escritorio fuerza un viewport ancho.

const COMPANY_ID = "00000000-0000-4000-8000-000000000001";
const MANAGER_ID = "00000000-0000-4000-8000-000000000002";
const TARGET_ID = "00000000-0000-4000-8000-000000000003";
const NOW = "2026-01-01T00:00:00Z";

const manager = {
    id: MANAGER_ID,
    email: "manager@example.com",
    first_name: "Marta",
    last_name: "Prueba",
    role: "user",
    is_active: true,
    is_manager: true,
    is_active_worker: false,
    must_change_password: false,
    is_2fa_enabled: false,
    is_impersonated: false,
    is_platform_admin: false,
    active_company_id: COMPANY_ID,
    active_role: "manager",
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
    worklog_definitions: {
        clase: { name: "Clase", unit: "hours", is_active: true, per_unit: true },
    },
    settings: { default_is_gross: false },
    platform_settings: {},
    created_at: NOW,
    updated_at: NOW,
};

const targetUser = {
    id: TARGET_ID,
    email: "ana@example.com",
    first_name: "Ana",
    last_name: "Monitora",
    role: "user",
    is_active: true,
    is_manager: false,
    is_active_worker: true,
    created_at: NOW,
};

async function mockApi(page: Page) {
    await page.route("**/api/**", async (route) => {
        const url = new URL(route.request().url());
        const path = url.pathname.replace(/^\/api/, "");
        const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });

        if (path === "/v2/me") return json(manager);
        if (path === "/v2/me/companies") return json([{ id: COMPANY_ID, name: company.name, role: "manager" }]);
        if (path === "/v2/modules/me") return json([]);
        if (path === `/v2/companies/${COMPANY_ID}`) return json(company);
        if (path === `/v2/companies/${COMPANY_ID}/settings`) return json({ id: COMPANY_ID, name: company.name, settings: company.settings });
        if (path === `/v2/users/${TARGET_ID}`) return json(targetUser);
        // Resto de lecturas (miembros, fichajes, tarifas...): sin datos.
        if (route.request().method() === "GET") return json([]);
        return json({});
    });
}

test.beforeEach(async ({ page }) => {
    // El tutorial de bienvenida se abre solo la primera vez y taparia la pantalla.
    await page.addInitScript((key) => window.localStorage.setItem(key, "1"), `tutorial-seen:${MANAGER_ID}`);
    await mockApi(page);
});

const volver = (page: Page) => page.getByRole("button", { name: "Volver", exact: true });

test("en el detalle de usuario (shell movil) hay exactamente una flecha Volver", async ({ page }) => {
    // Issue #756: la flecha la pone el layout; la pagina de detalle no lleva boton Volver propio.
    await page.goto(`/manager/users/${TARGET_ID}`);
    await page.waitForLoadState("networkidle");

    await expect(page.locator('[data-mobile-shell="true"]')).toBeVisible();
    await expect(volver(page)).toHaveCount(1);
});

test.describe("layout de escritorio", () => {
    test.use({ viewport: { width: 1280, height: 800 }, isMobile: false, hasTouch: false });

    test("en el detalle de usuario hay una sola flecha Volver", async ({ page }) => {
        // Issue #756: el layout de escritorio pone una flecha Volver y la pagina de detalle no aporta la suya.
        await page.goto(`/manager/users/${TARGET_ID}`);
        await page.waitForLoadState("networkidle");

        await expect(page.locator('[data-mobile-shell="true"]')).toHaveCount(0);
        await expect(volver(page)).toHaveCount(1);
    });
});
