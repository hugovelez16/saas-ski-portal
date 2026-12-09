import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.E2E_BASE_URL || "http://localhost:3000";

export default defineConfig({
    testDir: "e2e",
    outputDir: "e2e/.results",
    reporter: [["list"], ["html", { outputFolder: "playwright-report", open: "never" }]],
    use: {
        baseURL,
        trace: "retain-on-failure",
    },
    // Servidor propio solo si no hay uno ya levantado en baseURL.
    webServer: {
        command: "npm run dev",
        url: baseURL,
        reuseExistingServer: true,
        timeout: 120_000,
    },
    projects: [
        {
            name: "movil-vertical",
            use: {
                ...devices["Desktop Chrome"],
                viewport: { width: 390, height: 844 },
                isMobile: true,
                hasTouch: true,
            },
        },
        {
            name: "movil-horizontal",
            use: {
                ...devices["Desktop Chrome"],
                viewport: { width: 844, height: 390 },
                isMobile: true,
                hasTouch: true,
            },
        },
    ],
});
