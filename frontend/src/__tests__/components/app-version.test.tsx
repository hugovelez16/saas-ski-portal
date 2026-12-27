import { describe, it, expect, vi, afterEach, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

// La UI muestra la version desplegada leida de NEXT_PUBLIC_APP_VERSION.
// config.ts evalua la variable al importarse, por eso se recarga el modulo tras stubEnv.
async function renderAppVersion(props: { className?: string } = {}) {
    vi.resetModules();
    const { AppVersion } = await import("@/components/app-version");
    return render(<AppVersion {...props} />);
}

async function cargarVersionLabel(): Promise<string> {
    vi.resetModules();
    const { VERSION_LABEL } = await import("@/components/app-version");
    return VERSION_LABEL;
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

describe("AppVersion: solo texto, no es un boton (#643)", () => {
    // #643: la version deja de ser boton; se renderiza como span sin acciones.
    it("renderiza un span con data-testid app-version y no un boton", async () => {
        vi.stubEnv("NEXT_PUBLIC_APP_VERSION", "0.30.0-dev.2");

        await renderAppVersion();

        const version = screen.getByTestId("app-version");
        expect(version.tagName).toBe("SPAN");
        expect(screen.queryByRole("button")).not.toBeInTheDocument();
    });

    // #643: la version no tiene manejador de clic; pulsarla no abre las novedades del provider.
    it("pulsar la version no abre ningun dialogo aunque haya NovedadesProvider", async () => {
        vi.stubEnv("NEXT_PUBLIC_APP_VERSION", "0.30.0-dev.2");
        vi.resetModules();
        const { AppVersion } = await import("@/components/app-version");
        const { NovedadesProvider } = await import("@/context/NovedadesContext");
        render(
            <NovedadesProvider>
                <AppVersion />
            </NovedadesProvider>,
        );

        fireEvent.click(screen.getByTestId("app-version"));

        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
});

describe("VERSION_LABEL (#643)", () => {
    // #643: VERSION_LABEL coincide con el texto que muestra AppVersion.
    it("es 'v' seguido de la version cuando NEXT_PUBLIC_APP_VERSION esta definida", async () => {
        vi.stubEnv("NEXT_PUBLIC_APP_VERSION", "1.5.0");

        expect(await cargarVersionLabel()).toBe("v1.5.0");
    });

    // #643: sin version fijada en el build la etiqueta es 'dev' sin prefijo.
    it("es 'dev' sin prefijo cuando la variable no esta definida", async () => {
        delete process.env.NEXT_PUBLIC_APP_VERSION;

        expect(await cargarVersionLabel()).toBe("dev");
    });
});
