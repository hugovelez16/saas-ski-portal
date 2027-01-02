import { expect, test, type Page } from "@playwright/test";

// Issue #532: boton Volver, paginas legales y hojas deslizables en el shell movil.
// Como mobile-shell.spec.ts, la API se mockea entera (`/api/v2/*`): la sesion real va por cookies HttpOnly.
// Proyectos: movil-vertical (390x844) y movil-horizontal (844x390), ambos con puntero tactil.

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

const barra = (page: Page) => page.locator('nav[aria-label="Navegación principal"]');
const volver = (page: Page) => page.getByRole("button", { name: "Volver", exact: true });

// Gesto tactil de un dedo por CDP: baja en `desde`, sube hasta `hasta` en `duracionMs` y suelta.
async function deslizar(page: Page, x: number, desde: number, hasta: number, duracionMs: number) {
    const cdp = await page.context().newCDPSession(page);
    const pasos = 10;
    await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y: desde }] });
    for (let i = 1; i <= pasos; i++) {
        await new Promise((resolve) => setTimeout(resolve, duracionMs / pasos));
        const y = desde + ((hasta - desde) * i) / pasos;
        await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x, y }] });
    }
    await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    await cdp.detach();
}

async function abrirMas(page: Page) {
    await page.goto("/dashboard");
    await page.waitForLoadState("networkidle");
    await barra(page).getByRole("button", { name: /Más/ }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    // La hoja entra deslizandose: medir su caja antes de que acabe la animacion deja el toque fuera.
    await expect.poll(() => page.getByRole("dialog").evaluate((el) => el.getAnimations().length)).toBe(0);
}

// 1) Las entradas de la barra inferior no muestran Volver.
for (const ruta of ["/dashboard", "/calendar", "/list"]) {
    test(`sin Volver en la barra inferior: ${ruta}`, async ({ page }) => {
        await page.goto(ruta);
        await page.waitForLoadState("networkidle");

        await expect(page.locator('[data-mobile-shell="true"]')).toBeVisible();
        await expect(volver(page)).toHaveCount(0);
    });
}

// 2) Desde el avatar a Perfil y Volver regresa a la pantalla anterior.
test("desde /dashboard, Perfil por el avatar y Volver regresa a /dashboard", async ({ page }) => {
    await page.goto("/dashboard");
    await page.waitForLoadState("networkidle");

    await page.locator("header").getByRole("link", { name: "Perfil" }).click();
    await expect(page).toHaveURL(/\/profile$/);
    await expect(volver(page)).toBeVisible();

    await volver(page).click();
    await expect(page).toHaveURL(/\/dashboard$/);
});

// 3) Pestana nueva con /my-rates: sin historial propio, Volver lleva a /dashboard.
test("abrir /my-rates en una pestana nueva y Volver lleva a /dashboard", async ({ page }) => {
    const pestana = await page.context().newPage();
    await pestana.addInitScript((key) => window.localStorage.setItem(key, "1"), `tutorial-seen:${USER_ID}`);
    await mockApi(pestana);

    await pestana.goto("/my-rates");
    await pestana.waitForLoadState("networkidle");
    await volver(pestana).click();

    await expect(pestana).toHaveURL(/\/dashboard$/);
});

// 4) Las paginas legales muestran Volver y, desde /register, Volver regresa a /register.
for (const ruta of ["/privacidad", "/terminos", "/cookies", "/aviso-legal"]) {
    test(`pagina legal ${ruta} muestra Volver en la cabecera`, async ({ page }) => {
        await page.goto(ruta);

        await expect(page.locator("header").getByRole("button", { name: "Volver", exact: true })).toBeVisible();
    });
}

test("desde /register a /privacidad, Volver regresa a /register", async ({ page }) => {
    await page.goto("/register");
    await page.getByRole("link", { name: "política de privacidad", exact: true }).click();
    await expect(page).toHaveURL(/\/privacidad$/);

    await volver(page).click();
    await expect(page).toHaveURL(/\/register$/);
});

// 5) La hoja Mas se cierra deslizando, con la X y pulsando fuera. Un gesto corto y lento no la cierra.
test("la hoja Más se cierra deslizando hacia abajo", async ({ page }) => {
    await abrirMas(page);
    const hoja = page.getByRole("dialog");
    const caja = await hoja.boundingBox();
    expect(caja).not.toBeNull();

    const x = caja!.x + caja!.width / 2;
    const desde = caja!.y + 40;
    await deslizar(page, x, desde, desde + 150, 500);

    await expect(hoja).toBeHidden();
});

test("la hoja Más se cierra con la X", async ({ page }) => {
    await abrirMas(page);

    await page.getByRole("dialog").getByRole("button", { name: "Cerrar", exact: true }).click();

    await expect(page.getByRole("dialog")).toBeHidden();
});

test("la hoja Más se cierra al pulsar fuera de ella", async ({ page }) => {
    await abrirMas(page);
    const caja = await page.getByRole("dialog").boundingBox();
    expect(caja).not.toBeNull();
    // Por encima de la hoja solo queda el fondo de la superposicion.
    expect(caja!.y).toBeGreaterThan(5);

    await page.mouse.click(5, 5);

    await expect(page.getByRole("dialog")).toBeHidden();
});

test("un gesto corto y lento de 30 px no cierra la hoja Más", async ({ page }) => {
    await abrirMas(page);
    const hoja = page.getByRole("dialog");
    const caja = await hoja.boundingBox();
    expect(caja).not.toBeNull();

    const x = caja!.x + caja!.width / 2;
    const desde = caja!.y + 40;
    await deslizar(page, x, desde, desde + 30, 400);

    await expect(hoja).toBeVisible();
});

// Issue #743: el atras del sistema cierra la hoja antes de cambiar de pantalla.
test("atrás cierra la hoja Más sin cambiar de ruta y el siguiente atrás sale de la pantalla", async ({ page }) => {
    await page.goto("/calendar");
    await abrirMas(page);

    await page.goBack();
    await expect(page.getByRole("dialog")).toBeHidden();
    await expect(page).toHaveURL(/\/dashboard$/);

    await page.goBack();
    await expect(page).toHaveURL(/\/calendar$/);
});

test("cerrar la hoja Más con la X no deja entradas en el historial", async ({ page }) => {
    await page.goto("/calendar");
    await abrirMas(page);
    await page.getByRole("dialog").getByRole("button", { name: "Cerrar", exact: true }).click();
    await expect(page.getByRole("dialog")).toBeHidden();
    await expect.poll(() => page.evaluate(() => window.history.state?.__overlay ?? 0)).toBe(0);

    await page.goBack();
    await expect(page).toHaveURL(/\/calendar$/);
});

test("navegar desde la hoja Más: un solo atrás vuelve a la pantalla anterior", async ({ page }) => {
    await page.goto("/calendar");
    await abrirMas(page);
    await page.getByRole("dialog").getByRole("link", { name: "Perfil" }).click();
    await expect(page).toHaveURL(/\/profile$/);
    await expect(page.getByRole("dialog")).toBeHidden();

    await page.goBack();
    await expect(page).toHaveURL(/\/dashboard$/);

    await page.goBack();
    await expect(page).toHaveURL(/\/calendar$/);
});

test("alta desde el botón +: cerrar y atrás vuelve a la pantalla anterior sin reabrirla", async ({ page }) => {
    await page.goto("/dashboard");
    await page.waitForLoadState("networkidle");
    await barra(page).getByRole("link", { name: "Calendario" }).click();
    await expect(page).toHaveURL(/\/calendar$/);
    await barra(page).getByRole("button", { name: "Añadir registro" }).or(barra(page).getByRole("link", { name: "Añadir registro" })).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expect(page).toHaveURL(/\/calendar$/);

    await page.getByRole("dialog").getByRole("button", { name: "Cerrar", exact: true }).click();
    await expect(page.getByRole("dialog")).toBeHidden();
    await expect.poll(() => page.evaluate(() => window.history.state?.__overlay ?? 0)).toBe(0);

    await page.goBack();
    await expect(page).not.toHaveURL(/nuevo=1/);
    await expect(page.getByRole("dialog")).toBeHidden();
});

// 6) Login con 2FA y teclado virtual (viewport reducido a 390x420). Solo vertical.
test("2FA con teclado: el primer campo queda visible y Volver a iniciar sesión es alcanzable", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "movil-vertical", "solo aplica al viewport vertical");

    // AuthContext espera `requires_2fa` en la respuesta de /v2/auth/token. Esta ruta se registra despues
    // de mockApi y tiene prioridad sobre ella.
    await page.route("**/api/v2/auth/token", (route) =>
        route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify({ access_token: "", token_type: "bearer", requires_2fa: true }),
        }),
    );

    await page.goto("/login");
    await page.getByLabel("Correo electrónico").fill("worker@example.com");
    await page.getByLabel("Contraseña", { exact: true }).fill(crypto.randomUUID());
    await page.getByRole("button", { name: "Iniciar sesión" }).click();
    await expect(page.getByText("Código de Verificación")).toBeVisible();

    // Teclado virtual abierto: la altura visible baja de 844 a 420 px.
    await page.setViewportSize({ width: 390, height: 420 });
    const primerCampo = page.locator("#otp-0");
    await primerCampo.focus();
    await expect(primerCampo).toBeInViewport();

    const botonVolver = page.getByRole("button", { name: "Volver a iniciar sesión" });
    await botonVolver.scrollIntoViewIfNeeded();
    await expect(botonVolver).toBeInViewport();
});

// 7) Alta de turno con "+" y teclado abierto: el boton Crear sigue alcanzable. Solo vertical.
test("alta de turno con teclado abierto: el boton Crear es alcanzable", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "movil-vertical", "solo aplica al viewport vertical");

    await page.goto("/dashboard");
    await page.waitForLoadState("networkidle");
    await barra(page).getByRole("button", { name: "Añadir registro" }).click();

    const dialogo = page.getByRole("dialog");
    await expect(dialogo).toBeVisible();

    await page.setViewportSize({ width: 390, height: 420 });
    const campo = dialogo.locator("input, textarea, [role='combobox']").first();
    await campo.focus();

    const crear = dialogo.getByRole("button", { name: "Crear", exact: true });
    await crear.scrollIntoViewIfNeeded();
    await expect(crear).toBeInViewport();
});
