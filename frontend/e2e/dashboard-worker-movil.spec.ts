import { expect, test, type Page } from "@playwright/test";

// Issue #302: capturas y comprobaciones del dashboard movil de un worker.
// La sesion real va por cookies HttpOnly: aqui se mockea toda la API (`/api/v2/*`).
// Solo se ejecuta en el proyecto `movil-vertical`; en `movil-horizontal` se omite.

const COMPANY_ID = "00000000-0000-4000-8000-000000000001";
const USER_ID = "00000000-0000-4000-8000-000000000002";
const NOW = "2026-01-01T00:00:00Z";

// Fechas calculadas en ejecucion (no literales) para que el mes y el dia coincidan con la prueba.
const now = new Date();
const pad = (n: number) => String(n).padStart(2, "0");
const isoDay = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const TODAY = isoDay(now);
// Dias pasados del mes actual (offset 1 = ayer). Si hoy es el dia 1 se repite el dia 1.
const pastDay = (offset: number) => isoDay(new Date(now.getFullYear(), now.getMonth(), Math.max(1, now.getDate() - offset)));

type MockOptions = {
    managed: boolean;
    logs: Record<string, unknown>[];
};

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

const modules = [
    { id: "m1", code_name: "worker_daily_report", name: "Parte diario", description: null, is_active: true, created_at: NOW, updated_at: NOW },
    { id: "m2", code_name: "reports", name: "Informes", description: null, is_active: true, created_at: NOW, updated_at: NOW },
];

function buildCompany(managed: boolean) {
    return {
        id: COMPANY_ID,
        name: managed ? "Escuela Gestionada" : "Escuela Autonoma",
        is_active: true,
        is_managed: managed,
        tax_config: {},
        worklog_definitions: {},
        settings: { default_is_gross: false },
        platform_settings: {},
        created_at: NOW,
        updated_at: NOW,
    };
}

function autonomousLogs() {
    // Seis turnos en dias pasados del mes, con importe neto.
    return Array.from({ length: 6 }, (_, i) => ({
        id: `00000000-0000-4000-8000-0000000000${10 + i}`,
        user_id: USER_ID,
        company_id: COMPANY_ID,
        type: "clase",
        start_date: pastDay(i + 1),
        end_date: pastDay(i + 1),
        start_time: "09:00:00",
        end_time: "13:00:00",
        duration: 4,
        extra_data: {},
        description: `Turno de prueba ${i + 1}`,
        net_amount: 80 + i * 5,
        gross_amount: 100 + i * 5,
        group_id: null,
        warnings: [],
        calculation_snapshot: null,
        created_at: NOW,
        updated_at: NOW,
    }));
}

function managedLogs() {
    // Un turno de hoy de 09:00 a 11:00.
    return [
        {
            id: "00000000-0000-4000-8000-000000000020",
            user_id: USER_ID,
            company_id: COMPANY_ID,
            type: "clase",
            start_date: TODAY,
            end_date: TODAY,
            start_time: "09:00:00",
            end_time: "11:00:00",
            duration: 2,
            extra_data: {},
            description: "Clase de hoy",
            net_amount: 60,
            gross_amount: 70,
            group_id: null,
            warnings: [],
            calculation_snapshot: null,
            created_at: NOW,
            updated_at: NOW,
        },
    ];
}

async function mockApi(page: Page, { managed, logs }: MockOptions) {
    const company = buildCompany(managed);

    await page.route("**/api/**", async (route) => {
        const url = new URL(route.request().url());
        const path = url.pathname.replace(/^\/api/, "");
        const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });

        if (path === "/v2/me") return json(me);
        if (path === "/v2/me/companies") return json([{ id: COMPANY_ID, name: company.name, role: "worker" }]);
        if (path === "/v2/modules/me") return json(modules);
        if (path === `/v2/companies/${COMPANY_ID}`) return json(company);
        if (path === `/v2/companies/${COMPANY_ID}/settings`) return json({ id: COMPANY_ID, name: company.name, settings: company.settings });
        if (path === "/v2/work-logs") return json(logs);
        // Resto de lecturas (permisos, tarifas, resumenes, push...): sin datos.
        if (route.request().method() === "GET") return json([]);
        return json({});
    });
}

test.beforeEach(async ({ page }) => {
    // El tutorial de bienvenida se abre solo la primera vez y taparia la pantalla.
    await page.addInitScript((key) => window.localStorage.setItem(key, "1"), `tutorial-seen:${USER_ID}`);
});

test.describe("dashboard worker movil", () => {
    test("empresa autonoma: metricas, sin tabla, sin scroll horizontal y hoja de detalle", async ({ page }, testInfo) => {
        test.skip(testInfo.project.name !== "movil-vertical", "Solo se captura en el viewport vertical");
        await mockApi(page, { managed: false, logs: autonomousLogs() });

        await page.goto("/dashboard");
        await page.waitForLoadState("networkidle");

        for (const label of ["Horas del mes", "Turnos del mes", "Ingresos del mes", "Días de actividad"]) {
            await expect(page.getByText(label, { exact: true }).first()).toBeVisible();
        }
        await expect(page.getByRole("table")).toHaveCount(0);

        const fitsWidth = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
        expect(fitsWidth).toBe(true);

        await page.screenshot({ path: "e2e/screenshots/movil-vertical-dashboard-autonoma.png" });

        const recentSection = page.locator("section").filter({ has: page.getByRole("heading", { name: "Últimos turnos" }) });
        await recentSection.getByRole("button").first().click();

        const sheet = page.getByRole("dialog");
        await expect(sheet).toBeVisible();
        await expect(sheet.getByRole("button", { name: "Editar" })).toBeVisible();

        await page.screenshot({ path: "e2e/screenshots/movil-vertical-detalle-autonoma.png" });
    });

    test("empresa gestionada: clases de hoy, sin importes y sin acciones de edicion", async ({ page }, testInfo) => {
        test.skip(testInfo.project.name !== "movil-vertical", "Solo se captura en el viewport vertical");
        await mockApi(page, { managed: true, logs: managedLogs() });

        await page.goto("/dashboard");
        await page.waitForLoadState("networkidle");

        for (const label of ["Clases de hoy", "Horas esta semana", "Clases este mes"]) {
            await expect(page.getByText(label, { exact: true })).toBeVisible();
        }
        await expect(page.locator("body")).not.toContainText("€");

        await page.screenshot({ path: "e2e/screenshots/movil-vertical-dashboard-gestionada.png" });

        const todaySection = page.locator("section").filter({ has: page.getByRole("heading", { name: "Clases de hoy" }) });
        await todaySection.getByRole("button").first().click();

        const sheet = page.getByRole("dialog");
        await expect(sheet).toBeVisible();
        await expect(sheet.getByRole("button", { name: "Editar" })).toHaveCount(0);
        await expect(sheet.getByRole("button", { name: "Eliminar" })).toHaveCount(0);
    });
});
