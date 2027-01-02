import { expect, test, type Locator, type Page } from "@playwright/test";

// Issue #744: con una hoja abierta el aviso de error va arriba, se puede tocar y cerrar, no tapa
// el boton de accion y tocarlo no cierra la hoja. Solo proyectos movil; la API se mockea entera.
// El alta de turno no se rellena: sin cambios, un toque "fuera" cerraria el dialogo.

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
        // La hoja pide la membresia propia al abrirse, sin `silent`: su fallo lanza el aviso global.
        if (path === `/v2/companies/${COMPANY_ID}/members/me`) return json({ detail: DETALLE_ERROR }, 500);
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

async function sinAnimaciones(elemento: Locator) {
    await expect.poll(() => elemento.evaluate((el) => el.getAnimations().length)).toBe(0);
}

async function provocarError(page: Page) {
    await page.goto("/dashboard");
    await page.waitForLoadState("networkidle");
    await page.locator('nav[aria-label="Navegación principal"]').getByRole("button", { name: "Añadir registro" }).click();
    const dialogo = page.getByRole("dialog", { name: "Añadir registro" });
    await expect(dialogo.locator("#description")).toBeVisible();
    await sinAnimaciones(dialogo);

    const crear = dialogo.getByRole("button", { name: "Crear" });
    const aviso = page.locator("[data-toast-viewport] li").filter({ hasText: DETALLE_ERROR });
    await expect(aviso).toBeVisible();
    await sinAnimaciones(aviso);
    return { dialogo, crear, aviso };
}

async function hojaSigueAbierta(page: Page, dialogo: Locator) {
    // El cierre, si ocurriera, seria asincrono: se espera antes de afirmar que sigue abierta.
    await page.waitForTimeout(500);
    await expect(dialogo).toBeVisible();
    await expect(dialogo).toHaveAttribute("data-state", "open");
}

test("el aviso sale arriba y no tapa el boton de accion de la hoja", async ({ page }) => {
    const { crear, aviso } = await provocarError(page);

    await crear.scrollIntoViewIfNeeded();
    const caja = (await aviso.boundingBox())!;
    const boton = (await crear.boundingBox())!;
    const alto = page.viewportSize()!.height;

    expect(caja.y).toBeGreaterThanOrEqual(0);
    expect(caja.y, `aviso ${JSON.stringify(caja)}`).toBeLessThan(alto / 4);
    const solapan =
        caja.x < boton.x + boton.width &&
        caja.x + caja.width > boton.x &&
        caja.y < boton.y + boton.height &&
        caja.y + caja.height > boton.y;
    expect(solapan, `aviso ${JSON.stringify(caja)} / Crear ${JSON.stringify(boton)}`).toBe(false);
});

test("tocar el aviso llega al aviso y no cierra la hoja", async ({ page }) => {
    const { dialogo, aviso } = await provocarError(page);
    const caja = (await aviso.boundingBox())!;
    const centro = { x: caja.x + caja.width / 2, y: caja.y + caja.height / 2 };

    const dentro = await aviso.evaluate((el, p) => el.contains(document.elementFromPoint(p.x, p.y)), centro);
    expect(dentro).toBe(true);

    // Se toca el texto: el centro puede coincidir con el boton "Enviar a soporte".
    const texto = (await aviso.getByText(DETALLE_ERROR).boundingBox())!;
    await page.touchscreen.tap(texto.x + 4, texto.y + texto.height / 2);

    await hojaSigueAbierta(page, dialogo);
    await expect(aviso).toBeVisible();
});

test("cerrar el aviso con su boton no cierra la hoja", async ({ page }) => {
    const { dialogo, aviso } = await provocarError(page);

    await aviso.locator("[toast-close]").tap();

    await expect(aviso).toHaveCount(0);
    await hojaSigueAbierta(page, dialogo);
});
