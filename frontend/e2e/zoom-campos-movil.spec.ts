import { expect, test, type Page } from "@playwright/test";

// Issue #742: iOS amplia la pagina al enfocar un campo con font-size menor de 16 px.
// Los campos deben calcular al menos 16 px para que el navegador no haga zoom.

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

// Issue #742, criterio de zoom: un campo real del formulario de registro no provoca zoom en iOS.
test("campo real de /register calcula font-size de al menos 16 px", async ({ page }) => {
    await page.goto("/register");
    await page.waitForLoadState("networkidle");

    const field = page.locator("form input:not([type='hidden'])").first();
    await expect(field).toBeVisible();

    const fontSize = await field.evaluate((el) => parseFloat(getComputedStyle(el).fontSize));
    expect(fontSize).toBeGreaterThanOrEqual(16);
});

// Issue #742, criterio de zoom: la regla fuera de @layer gana a las utilidades text-sm de Tailwind v4.
test("input, select y textarea con text-sm y contenedor de 12 px calculan al menos 16 px", async ({ page }) => {
    await page.goto("/register");
    await page.waitForLoadState("networkidle");

    const sizes = await page.evaluate(() => {
        const wrapper = document.createElement("div");
        wrapper.style.fontSize = "12px";
        wrapper.innerHTML = `
            <input data-testid="zoom-input" type="text" class="text-sm" />
            <select data-testid="zoom-select" class="text-sm"><option>Uno</option></select>
            <textarea data-testid="zoom-textarea" class="text-sm"></textarea>
        `;
        document.body.appendChild(wrapper);

        const sizeOf = (testId: string) => {
            const el = document.querySelector(`[data-testid="${testId}"]`);
            if (!el) throw new Error(`No existe el elemento ${testId}`);
            return parseFloat(getComputedStyle(el).fontSize);
        };

        return {
            input: sizeOf("zoom-input"),
            select: sizeOf("zoom-select"),
            textarea: sizeOf("zoom-textarea"),
        };
    });

    expect(sizes.input).toBeGreaterThanOrEqual(16);
    expect(sizes.select).toBeGreaterThanOrEqual(16);
    expect(sizes.textarea).toBeGreaterThanOrEqual(16);
});
