import { expect, test, type Page } from "@playwright/test";

// La sesion real va por cookies HttpOnly: aqui se mockea toda la API (`/api/v2/*`).
// Proyectos: movil-vertical (390x844) y movil-horizontal (844x390), ambos con puntero tactil (#301, #562).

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
    // Tipo de turno activo: sin el, el "Añadir registro" no aparece (#338, #562).
    worklog_definitions: {
        clase: { name: "Clase", unit: "hours", is_active: true, per_unit: true },
    },
    settings: { default_is_gross: false },
    platform_settings: {},
    created_at: NOW,
    updated_at: NOW,
};

const modules = [
    { id: "m1", code_name: "worker_daily_report", name: "Parte diario", description: null, is_active: true, created_at: NOW, updated_at: NOW },
    { id: "m2", code_name: "reports", name: "Informes", description: null, is_active: true, created_at: NOW, updated_at: NOW },
];

const today = new Date().toISOString().slice(0, 10);
const workLogs = [
    {
        id: "00000000-0000-4000-8000-000000000010",
        user_id: USER_ID,
        company_id: COMPANY_ID,
        type: "clase",
        start_date: today,
        end_date: today,
        start_time: "09:00:00",
        end_time: "13:00:00",
        duration: 4,
        extra_data: {},
        description: "Clase de prueba",
        net_amount: 80,
        gross_amount: 100,
        group_id: null,
        warnings: [],
        calculation_snapshot: null,
        created_at: NOW,
        updated_at: NOW,
    },
];

async function mockApi(page: Page) {
    await page.route("**/api/**", async (route) => {
        const url = new URL(route.request().url());
        const path = url.pathname.replace(/^\/api/, "");
        const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });

        if (path === "/v2/me") return json(me);
        if (path === "/v2/me/companies") return json([{ id: COMPANY_ID, name: company.name, role: "worker" }]);
        if (path === "/v2/modules/me") return json(modules);
        if (path === `/v2/companies/${COMPANY_ID}`) return json(company);
        if (path === `/v2/companies/${COMPANY_ID}/settings`) return json({ id: COMPANY_ID, name: company.name, settings: company.settings });
        if (path === "/v2/work-logs") return json(workLogs);
        // Resto de lecturas (permisos, tarifas, resumenes, push...): sin datos.
        if (route.request().method() === "GET") return json([]);
        return json({});
    });
}

test.beforeEach(async ({ page }) => {
    // El tutorial de bienvenida se abre solo la primera vez y taparia la pantalla.
    await page.addInitScript((key) => window.localStorage.setItem(key, "1"), `tutorial-seen:${USER_ID}`);
    await mockApi(page);
});

const SCREENS = [
    { name: "dashboard", path: "/dashboard" },
    { name: "calendario", path: "/calendar" },
    { name: "lista", path: "/list" },
];

for (const screen of SCREENS) {
    test(`pantalla ${screen.name}`, async ({ page }, testInfo) => {
        await page.goto(screen.path);
        await page.waitForLoadState("networkidle");

        // #562: en horizontal de telefono tambien se ve el shell movil y no el escritorio.
        const nav = page.locator('nav[aria-label="Navegación principal"]');
        await expect(nav).toBeVisible();
        await expect(page.locator('[data-mobile-shell="true"]')).toBeVisible();

        await page.screenshot({ path: `e2e/screenshots/${testInfo.project.name}-${screen.name}.png`, fullPage: false });
    });
}

test("hoja Más", async ({ page }, testInfo) => {
    await page.goto("/dashboard");
    await page.waitForLoadState("networkidle");

    // #562: "Más" abre la hoja tanto en vertical como en horizontal.
    const nav = page.locator('nav[aria-label="Navegación principal"]');
    await expect(nav).toBeVisible();
    await nav.getByRole("button", { name: /Más/ }).click();
    await expect(page.getByRole("dialog")).toBeVisible();

    await page.screenshot({ path: `e2e/screenshots/${testInfo.project.name}-hoja-mas.png` });
});

test("barra inferior compacta en horizontal (max. 64 px)", async ({ page }, testInfo) => {
    // #562: en 390 px de alto la barra no puede ocupar mas de 64 px
    test.skip(testInfo.project.name !== "movil-horizontal", "solo aplica a horizontal");
    await page.goto("/dashboard");
    await page.waitForLoadState("networkidle");

    const box = await page.locator('nav[aria-label="Navegación principal"]').boundingBox();
    expect(box).not.toBeNull();
    expect(box!.height).toBeLessThanOrEqual(64);
});

test("sin menu lateral de escritorio en el shell movil", async ({ page }) => {
    // #562: el escritorio tiene su menu propio (data-tutorial="menu"); en telefono no debe aparecer
    await page.goto("/dashboard");
    await page.waitForLoadState("networkidle");

    await expect(page.locator('[data-mobile-shell="true"]')).toBeVisible();
    await expect(page.locator('[data-tutorial="menu"]')).toHaveCount(0);
});

test("Añadir registro abre un dialogo con el formulario alcanzable", async ({ page }, testInfo) => {
    // #562: el "+" de la barra debe abrir el alta de turno sin cortar el contenido en horizontal
    await page.goto("/dashboard");
    await page.waitForLoadState("networkidle");

    const nav = page.locator('nav[aria-label="Navegación principal"]');
    const addButton = nav.getByRole("button", { name: "Añadir registro" });
    await expect(addButton).toBeVisible();
    await addButton.click();

    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    const submit = dialog.getByRole("button", { name: "Crear", exact: true });
    await submit.scrollIntoViewIfNeeded();
    await expect(submit).toBeInViewport();

    await page.screenshot({ path: `e2e/screenshots/${testInfo.project.name}-alta-registro.png` });
});
