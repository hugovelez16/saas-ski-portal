import { describe, it, expect, vi, afterEach, beforeEach } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";

// La UI muestra la version desplegada leida de NEXT_PUBLIC_APP_VERSION.
// config.ts evalua la variable al importarse, por eso se recarga el modulo tras stubEnv.
async function renderAppVersion(props: { className?: string } = {}) {
    vi.resetModules();
    const { AppVersion } = await import("@/components/app-version");
    return render(<AppVersion {...props} />);
}

// Issue #614: AppVersion abre las novedades del NovedadesProvider, no tiene dialogo propio.
async function renderAppVersionConNovedades() {
    vi.resetModules();
    const { AppVersion } = await import("@/components/app-version");
    const { NovedadesProvider } = await import("@/context/NovedadesContext");
    return render(
        <NovedadesProvider>
            <AppVersion />
        </NovedadesProvider>,
    );
}

beforeEach(() => {
    localStorage.clear();
    vi.stubGlobal(
        "matchMedia",
        vi.fn().mockImplementation((query: string) => ({
            matches: false,
            media: query,
            addEventListener: vi.fn(),
            removeEventListener: vi.fn(),
        })),
    );
});

afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
    localStorage.clear();
});

describe("AppVersion", () => {
    it("muestra la version con prefijo v cuando NEXT_PUBLIC_APP_VERSION esta definida", async () => {
        vi.stubEnv("NEXT_PUBLIC_APP_VERSION", "0.30.0-dev.2");

        await renderAppVersion();

        expect(screen.getByTestId("app-version")).toHaveTextContent(/^v0\.30\.0-dev\.2$/);
    });

    it("muestra 'dev' sin prefijo cuando la variable no esta definida", async () => {
        delete process.env.NEXT_PUBLIC_APP_VERSION;

        await renderAppVersion();

        expect(screen.getByTestId("app-version").textContent).toBe("dev");
    });

    it("muestra 'dev' sin prefijo cuando la variable vale 'dev'", async () => {
        vi.stubEnv("NEXT_PUBLIC_APP_VERSION", "dev");

        await renderAppVersion();

        expect(screen.getByTestId("app-version").textContent).toBe("dev");
    });

    it("acepta clases adicionales para adaptarse al contenedor", async () => {
        vi.stubEnv("NEXT_PUBLIC_APP_VERSION", "0.30.0-dev.2");

        await renderAppVersion({ className: "text-slate-300" });

        expect(screen.getByTestId("app-version")).toHaveClass("text-slate-300");
    });
});

describe("AppVersion: novedades (#614)", () => {
    // Issue #614: el boton conserva su etiqueta accesible con la version.
    it("conserva la aria-label 'Ver novedades, versión' con la etiqueta de version", async () => {
        vi.stubEnv("NEXT_PUBLIC_APP_VERSION", "0.30.0-dev.2");

        await renderAppVersionConNovedades();

        expect(screen.getByTestId("app-version")).toHaveAttribute(
            "aria-label",
            "Ver novedades, versión v0.30.0-dev.2",
        );
    });

    // Issue #614: pulsar la version abre el dialogo de novedades del provider.
    it("pulsar la version abre el dialogo de novedades", async () => {
        vi.stubEnv("NEXT_PUBLIC_APP_VERSION", "0.30.0-dev.2");

        await renderAppVersionConNovedades();

        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

        fireEvent.click(screen.getByTestId("app-version"));

        const dialogo = screen.getByRole("dialog");
        expect(within(dialogo).getByRole("heading", { name: "Novedades" })).toBeInTheDocument();
    });

    // Issue #614: AppVersion no monta un dialogo propio; solo existe el del provider.
    it("al abrir las novedades solo hay un dialogo en pantalla", async () => {
        vi.stubEnv("NEXT_PUBLIC_APP_VERSION", "0.30.0-dev.2");

        await renderAppVersionConNovedades();

        fireEvent.click(screen.getByTestId("app-version"));

        expect(screen.getAllByRole("dialog")).toHaveLength(1);
    });
});
