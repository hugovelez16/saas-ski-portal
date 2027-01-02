import { expect, test, type Page } from "@playwright/test";

// Issue #661: el aviso de push no debe desplazar la pagina movil (scroll vertical en el shell).
// Escenarios: dashboard y calendario en vista de dia, con y sin aviso de push visible, en dos viewports.
// La sesion real va por cookies HttpOnly: aqui se mockea toda la API (`/api/v2/*`).
// Solo se ejecuta en el proyecto `movil-vertical`; en el resto se omite.

const COMPANY_ID = "00000000-0000-4000-8000-000000000001";
const USER_ID = "00000000-0000-4000-8000-000000000002";
const NOW = "2026-01-01T00:00:00Z";

const now = new Date();
const pad = (n: number) => String(n).padStart(2, "0");
const isoDay = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const TODAY = isoDay(now);
const firstDayOfMonth = isoDay(new Date(now.getFullYear(), now.getMonth(), 1));
const lastDayOfMonth = isoDay(new Date(now.getFullYear(), now.getMonth() + 1, 0));

const VIEWPORTS = [
    { width: 390, height: 844 },
    { width: 375, height: 667 },
];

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

// Un tipo de turno activo con unidad `hours` (R-TAR: getActiveWorklogDefinitions / hasActiveHoursWorklogType).
// Sin el, /calendar no ofrece la vista de dia con horas.
const worklogDefinitions = {
    clase: { label: "Clase", unit: "hours", options: [], is_active: true },
};

function buildCompany() {
    return {
        id: COMPANY_ID,
        name: "Escuela Autonoma",
        is_active: true,
        is_managed: false,
        tax_config: {},
        worklog_definitions: worklogDefinitions,
        settings: { default_is_gross: false },
        platform_settings: {},
        created_at: NOW,
        updated_at: NOW,
    };
}

// Resumen vacio con la forma snake_case de `WorkLogSummaryV2` (se adapta a WorkLogSummary en el cliente).
function emptySummary() {
    return {
        start_date: firstDayOfMonth,
        end_date: lastDayOfMonth,
        totals: {
            logs_count: 0,
            total_hours: 0,
            total_days: 0,
            fixed_count: 0,
            total_net: 0,
            total_gross: 0,
            unique_days: 0,
            active_users: 1,
        },
        by_type: [],
        by_day: [],
        by_user: [],
    };
}

// Preferencias de push (GET /v2/companies/{id}/push-preferences/me). Sin aviso: push_enabled true.
function pushPreferences(pushEnabled: boolean) {
    return {
        push_enabled: pushEnabled,
        push_work_logs: true,
        push_broadcasts: true,
        quiet_hours: null,
        consent_at: null,
        consent_revoked_at: null,
    };
}

async function mockApi(page: Page, { pushEnabled }: { pushEnabled: boolean }) {
    const company = buildCompany();

    await page.route("**/api/**", async (route) => {
        const url = new URL(route.request().url());
        const path = url.pathname.replace(/^\/api/, "");
        const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });

        if (path === "/v2/me") return json(me);
        if (path === "/v2/me/companies") return json([{ id: COMPANY_ID, name: company.name, role: "worker" }]);
        if (path === "/v2/modules/me") return json(modules);
        if (path === `/v2/companies/${COMPANY_ID}`) return json(company);
        if (path === `/v2/companies/${COMPANY_ID}/settings`) return json({ id: COMPANY_ID, name: company.name, settings: company.settings });
        if (path === `/v2/companies/${COMPANY_ID}/push-preferences/me`) return json(pushPreferences(pushEnabled));
        // Logs vacios: sin turnos.
        if (path === "/v2/work-logs") return json([]);
        if (path === "/v2/work-logs/summary") return json(emptySummary());
        // Resto de lecturas (permisos, tarifas, etc.): sin datos.
        if (route.request().method() === "GET") return json([]);
        return json({});
    });
}

/** Medida del contenedor principal del shell movil: desbordamiento vertical en px. */
async function medirScroll(page: Page) {
    return page.evaluate(() => {
        const main = document.querySelector("[data-mobile-shell] main") as HTMLElement | null;
        if (!main) return { scrollHeight: -1, clientHeight: -1, overflow: Number.POSITIVE_INFINITY };
        return {
            scrollHeight: main.scrollHeight,
            clientHeight: main.clientHeight,
            overflow: main.scrollHeight - main.clientHeight,
        };
    });
}

/** Afirma sin scroll vertical en el shell. El mensaje incluye scrollHeight y clientHeight medidos. */
async function afirmarSinScrollVertical(page: Page) {
    let ultima = { scrollHeight: -1, clientHeight: -1, overflow: Number.POSITIVE_INFINITY };
    try {
        await expect
            .poll(async () => {
                ultima = await medirScroll(page);
                return ultima.overflow;
            }, { timeout: 5000 })
            .toBeLessThanOrEqual(0);
    } catch (error) {
        const detalle = `scrollHeight=${ultima.scrollHeight}, clientHeight=${ultima.clientHeight}`;
        throw new Error(`[INFO] Scroll vertical en [data-mobile-shell] main: ${detalle}\n${(error as Error).message}`);
    }
}

test.beforeEach(async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "movil-vertical", "Solo se ejecuta en el viewport vertical");
    // El tutorial de bienvenida se abre solo la primera vez y taparia la pantalla.
    await page.addInitScript((key) => window.localStorage.setItem(key, "1"), `tutorial-seen:${USER_ID}`);
});

test.describe("aviso de push sin scroll en movil (#661)", () => {
    for (const viewport of VIEWPORTS) {
        const tamano = `${viewport.width}x${viewport.height}`;

        for (const avisoVisible of [true, false]) {
            const etiqueta = avisoVisible ? "con aviso visible" : "sin aviso";

            test(`dashboard ${tamano} ${etiqueta}: sin scroll vertical`, async ({ page }) => {
                // Issue #661: el aviso de push no debe desplazar la pagina.
                await page.setViewportSize(viewport);
                await mockApi(page, { pushEnabled: !avisoVisible });

                await page.goto("/dashboard");
                await page.waitForLoadState("networkidle");

                if (avisoVisible) {
                    await expect(page.getByText("Avisos de turno").first()).toBeVisible();
                } else {
                    await expect(page.getByText("Avisos de turno")).toHaveCount(0);
                }

                await afirmarSinScrollVertical(page);
            });

            test(`calendario vista dia ${tamano} ${etiqueta}: sin scroll vertical y .fc con altura`, async ({ page }) => {
                // Issue #661: el aviso de push no debe desplazar la pagina en la vista de dia.
                await page.setViewportSize(viewport);
                await mockApi(page, { pushEnabled: !avisoVisible });

                await page.goto("/calendar");
                await page.waitForLoadState("networkidle");

                if (avisoVisible) {
                    await expect(page.getByText("Avisos de turno").first()).toBeVisible();
                } else {
                    await expect(page.getByText("Avisos de turno")).toHaveCount(0);
                }

                // Boton "Día" de la barra del calendario en movil (MOBILE_BUTTON_TEXT.day). Se persiste en localStorage.
                await page.getByRole("button", { name: "Día", exact: true }).click();
                await expect(page.locator(".fc").first()).toBeVisible();

                await afirmarSinScrollVertical(page);

                // Issue #661: la vista de dia conserva un area de calendario util.
                const alturaFc = await page.locator(".fc").first().evaluate((el) => el.getBoundingClientRect().height);
                expect(alturaFc, `altura de .fc: ${alturaFc}px`).toBeGreaterThanOrEqual(250);
            });
        }
    }
});
