import { expect, test, type Locator, type Page, type TestInfo } from "@playwright/test";

// Issue #644: por debajo de 640 px `DialogContent` es una hoja inferior.
// Como navegacion-y-hojas-movil.spec.ts, la API se mockea entera. Solo proyecto movil-vertical.
// Chromium no emula el teclado virtual: window.visualViewport se sustituye por un doble.
// Con E2E_SHOTS_DIR las capturas se guardan en ese directorio; sin ella, en el de resultados.

const COMPANY_ID = "00000000-0000-4000-8000-000000000001";
const USER_ID = "00000000-0000-4000-8000-000000000002";
const NOW = "2026-01-01T00:00:00Z";
const ANCHO = 390;
const ALTO = 844;
const ALTO_CON_TECLADO = 500;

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

function turnoDeHoy() {
    const hoy = new Date().toISOString().slice(0, 10);
    return {
        id: "00000000-0000-4000-8000-000000000003",
        user_id: USER_ID,
        company_id: COMPANY_ID,
        type: "clase",
        start_date: hoy,
        end_date: hoy,
        start_time: "10:00:00",
        end_time: "12:00:00",
        duration: 2,
        extra_data: { datos: {}, opciones: {} },
        description: "Clase de iniciacion",
        net_amount: 40,
        gross_amount: 50,
        created_at: NOW,
        updated_at: NOW,
    };
}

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
        // El listado exige la cabecera X-Total-Count.
        if (path === "/v2/work-logs" && route.request().method() === "GET") {
            return route.fulfill({
                status: 200,
                contentType: "application/json",
                headers: { "x-total-count": "1" },
                body: JSON.stringify([turnoDeHoy()]),
            });
        }
        if (route.request().method() === "GET") return json([]);
        return json({});
    });
}

// Doble de window.visualViewport: window.__teclado(altura) cambia la altura visible y emite resize.
async function sustituirVisualViewport(page: Page) {
    await page.addInitScript(() => {
        const doble = Object.assign(new EventTarget(), {
            width: window.innerWidth,
            height: window.innerHeight,
            offsetTop: 0,
            offsetLeft: 0,
            pageTop: 0,
            pageLeft: 0,
            scale: 1,
        });
        Object.defineProperty(window, "visualViewport", { configurable: true, get: () => doble });
        (window as unknown as { __teclado: (altura: number) => void }).__teclado = (altura) => {
            doble.width = window.innerWidth;
            doble.height = altura;
            doble.dispatchEvent(new Event("resize"));
        };
    });
}

test.beforeEach(async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "movil-vertical", "solo aplica al viewport vertical");
    await page.addInitScript((key) => window.localStorage.setItem(key, "1"), `tutorial-seen:${USER_ID}`);
    await sustituirVisualViewport(page);
    await mockApi(page);
});

const barra = (page: Page) => page.locator('nav[aria-label="Navegación principal"]');

async function sinAnimaciones(dialogo: Locator) {
    await expect.poll(() => dialogo.evaluate((el) => el.getAnimations().length)).toBe(0);
}

async function capturar(page: Page, testInfo: TestInfo, nombre: string) {
    const directorio = process.env.E2E_SHOTS_DIR;
    await page.screenshot({ path: directorio ? `${directorio}/${nombre}.png` : testInfo.outputPath(`${nombre}.png`) });
}

async function abrirAltaDeTurno(page: Page): Promise<Locator> {
    await page.goto("/dashboard");
    await page.waitForLoadState("networkidle");
    await barra(page).getByRole("button", { name: "Añadir registro" }).click();
    const dialogo = page.getByRole("dialog", { name: "Añadir registro" });
    await expect(dialogo.locator("#description")).toBeVisible();
    await sinAnimaciones(dialogo);
    return dialogo;
}

async function abrirSoporte(page: Page): Promise<Locator> {
    await page.goto("/dashboard");
    await page.waitForLoadState("networkidle");
    await barra(page).getByRole("button", { name: /Más/ }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Soporte", exact: true }).click();
    const dialogo = page.getByRole("dialog", { name: "Contactar con soporte" });
    await expect(dialogo).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(1);
    await sinAnimaciones(dialogo);
    return dialogo;
}

const formularios = [
    // `desborda`: con teclado el contenido no cabe en la hoja y el cuerpo tiene que desplazarse.
    { nombre: "turno", abrir: abrirAltaDeTurno, campo: (d: Locator) => d.locator("#description"), desborda: true },
    { nombre: "soporte", abrir: abrirSoporte, campo: (d: Locator) => d.getByLabel("Descripción"), desborda: false },
];

async function sinDesbordeHorizontal(dialogo: Locator) {
    const cuerpo = dialogo.getByTestId("dialog-body");
    const medidas = await cuerpo.evaluate((el) => ({
        overflowY: getComputedStyle(el).overflowY,
        sobra: el.scrollWidth - el.clientWidth,
    }));
    expect(medidas.overflowY).toBe("auto");
    expect(medidas.sobra).toBeLessThanOrEqual(0);
}

// El titulo ocupa todo el ancho: se compara la caja de su texto con la del boton Cerrar.
async function sinSolapeTituloCerrar(dialogo: Locator) {
    const titulo = await dialogo.getByRole("heading").first().evaluate((el) => {
        const rango = document.createRange();
        rango.selectNodeContents(el);
        const { left, right, top, bottom } = rango.getBoundingClientRect();
        return { left, right, top, bottom };
    });
    const cerrar = (await dialogo.getByRole("button", { name: "Cerrar", exact: true }).boundingBox())!;
    const solapan =
        titulo.left < cerrar.x + cerrar.width &&
        titulo.right > cerrar.x &&
        titulo.top < cerrar.y + cerrar.height &&
        titulo.bottom > cerrar.y;
    expect(solapan, `titulo ${JSON.stringify(titulo)} / Cerrar ${JSON.stringify(cerrar)}`).toBe(false);
}

async function tocarFuera(page: Page, dialogo: Locator) {
    const caja = (await dialogo.boundingBox())!;
    expect(caja.y).toBeGreaterThan(12);
    await page.touchscreen.tap(ANCHO / 2, caja.y / 2);
}

for (const { nombre, abrir, campo, desborda } of formularios) {
    test(`${nombre}: hoja anclada abajo, sin teclado`, async ({ page }, testInfo) => {
        const dialogo = await abrir(page);
        await capturar(page, testInfo, `${nombre}-sin-teclado`);

        const caja = (await dialogo.boundingBox())!;
        expect(caja.x).toBeCloseTo(0, 0);
        expect(caja.width).toBeCloseTo(ANCHO, 0);
        expect(caja.y + caja.height).toBeCloseTo(ALTO, 0);
        await expect(dialogo.getByTestId("dialog-handle")).toBeVisible();
        await sinDesbordeHorizontal(dialogo);
        await sinSolapeTituloCerrar(dialogo);

        // El cuerpo desplazado hasta el final deja visible el ultimo boton.
        await dialogo.getByTestId("dialog-body").evaluate((el) => el.scrollTo(0, el.scrollHeight));
        await capturar(page, testInfo, `${nombre}-sin-teclado-final`);
    });

    test(`${nombre}: con teclado la hoja queda sobre el y el campo enfocado visible`, async ({ page }, testInfo) => {
        const dialogo = await abrir(page);
        const enfocado = campo(dialogo);
        await enfocado.focus();
        await page.evaluate((altura) => (window as unknown as { __teclado: (a: number) => void }).__teclado(altura), ALTO_CON_TECLADO);

        await expect
            .poll(async () => {
                const c = (await dialogo.boundingBox())!;
                return Math.round(c.y + c.height);
            })
            .toBe(ALTO_CON_TECLADO);
        await capturar(page, testInfo, `${nombre}-con-teclado`);

        const hoja = (await dialogo.boundingBox())!;
        expect(hoja.height).toBeLessThanOrEqual(ALTO_CON_TECLADO - 32 + 0.5);
        expect(hoja.y).toBeGreaterThanOrEqual(0);
        await expect(enfocado).toBeFocused();
        const cajaCampo = (await enfocado.boundingBox())!;
        expect(cajaCampo.y).toBeGreaterThanOrEqual(hoja.y);
        expect(cajaCampo.y + cajaCampo.height).toBeLessThanOrEqual(ALTO_CON_TECLADO);
        await sinDesbordeHorizontal(dialogo);

        const cuerpo = dialogo.getByTestId("dialog-body");
        const recorrido = await cuerpo.evaluate((el) => {
            el.scrollTo(0, 0);
            const inicio = el.scrollTop;
            el.scrollTo(0, el.scrollHeight);
            return { inicio, fin: el.scrollTop, sobra: el.scrollHeight - el.clientHeight };
        });
        if (desborda) {
            expect(recorrido.sobra).toBeGreaterThan(0);
            expect(recorrido.fin).toBeGreaterThan(recorrido.inicio);
        }
        // Tras desplazar hasta el final, el ultimo boton queda dentro de la hoja.
        const ultimo = (await dialogo.getByRole("button", { name: "Cancelar" }).boundingBox())!;
        expect(ultimo.y + ultimo.height).toBeLessThanOrEqual(ALTO_CON_TECLADO);
        await capturar(page, testInfo, `${nombre}-con-teclado-final`);
    });

    test(`${nombre}: tocar fuera sin haber escrito cierra`, async ({ page }) => {
        const dialogo = await abrir(page);

        await tocarFuera(page, dialogo);

        await expect(page.getByRole("dialog")).toHaveCount(0);
    });

    test(`${nombre}: tocar fuera tras escribir no cierra`, async ({ page }) => {
        const dialogo = await abrir(page);
        await campo(dialogo).fill("Texto sin enviar");

        await tocarFuera(page, dialogo);
        // El cierre, si ocurriera, seria asincrono: se espera antes de afirmar que sigue abierto.
        await page.waitForTimeout(500);

        await expect(dialogo).toBeVisible();
        await expect(dialogo).toHaveAttribute("data-state", "open");
        await expect(campo(dialogo)).toHaveValue("Texto sin enviar");
    });
}

// Solo captura de un dialogo informativo para revision visual.
test("captura: detalle de turno", async ({ page }, testInfo) => {
    await page.goto("/list");
    await page.waitForLoadState("networkidle");
    await page.getByText("Clase de iniciacion").first().click();
    const dialogo = page.getByRole("dialog");
    await expect(dialogo).toBeVisible();
    await sinAnimaciones(dialogo);
    await capturar(page, testInfo, "detalle-turno");
});
