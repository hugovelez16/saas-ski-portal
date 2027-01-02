import { expect, test, type Page } from "@playwright/test";

// Issue #760: sin seleccion de texto en la interfaz movil. Los proyectos movil-vertical y
// movil-horizontal tienen hasTouch/isMobile, por lo que la media query (pointer: coarse) aplica.

// La sesion real va por cookies HttpOnly: aqui se mockea toda la API (`/api/v2/*`).
async function mockApi(page: Page) {
    await page.route("**/api/**", async (route) => {
        const url = new URL(route.request().url());
        const path = url.pathname.replace(/^\/api/, "");
        if (path === "/v2/me") {
            return route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "No autenticado" }) });
        }
        return route.fulfill({ status: 200, contentType: "application/json", body: "{}" });
    });
}

test.beforeEach(async ({ page }) => {
    await mockApi(page);
});

// Issue #760, criterio de cuerpo: el texto de la pagina no se selecciona al mantener pulsado.
test("body calcula user-select none en la pagina de login movil", async ({ page }) => {
    await page.goto("/login");
    await page.waitForLoadState("networkidle");

    const bodySelect = await page.evaluate(() => {
        const style = getComputedStyle(document.body);
        return style.getPropertyValue("user-select") || style.getPropertyValue("-webkit-user-select");
    });
    expect(bodySelect).toBe("none");
});

// Issue #760, criterio de campos: un campo del formulario de login sigue permitiendo seleccion y edicion.
test("un input del formulario de login calcula user-select distinto de none", async ({ page }) => {
    await page.goto("/login");
    await page.waitForLoadState("networkidle");

    const field = page.locator("form input:not([type='hidden'])").first();
    await expect(field).toBeVisible();

    const userSelect = await field.evaluate((el) => {
        const style = getComputedStyle(el);
        return style.getPropertyValue("user-select") || style.getPropertyValue("-webkit-user-select");
    });
    expect(userSelect).not.toBe("none");
    expect(userSelect).toBe("text");
});

// Issue #760, criterio de zonas marcadas: un elemento con data-selectable conserva la seleccion de texto.
test("un elemento con data-selectable calcula user-select text", async ({ page }) => {
    await page.goto("/login");
    await page.waitForLoadState("networkidle");

    const userSelect = await page.evaluate(() => {
        const zone = document.createElement("p");
        zone.setAttribute("data-selectable", "");
        zone.textContent = "Texto seleccionable";
        document.body.appendChild(zone);
        const style = getComputedStyle(zone);
        return style.getPropertyValue("user-select") || style.getPropertyValue("-webkit-user-select");
    });
    expect(userSelect).toBe("text");
});
