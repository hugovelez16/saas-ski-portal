// Tests de la hoja "Más" del shell movil (#301, reorganizacion del menu #327).
// Las entradas se agrupan en Cuenta, Ayuda y Sesión; cada entrada es un objetivo
// tactil de al menos 44 px (min-h-11).
// #557: la hoja se acorta (sin Cambiar contexto, Asistente, WhatsApp ni Información legal).

import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within, fireEvent, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Home } from "lucide-react";
import { MoreSheet, type MoreSheetItem } from "@/components/mobile/more-sheet";
import { INSTALL_IPHONE_STEP_ID } from "@/lib/help";
import { WHATSAPP_NUMBER } from "@/lib/landing-contact";

const mocks = vi.hoisted(() => ({
    logout: vi.fn(),
    stopImpersonation: vi.fn(),
    openSupportReport: vi.fn(),
    startTutorial: vi.fn(),
    startTutorialAtStep: vi.fn(),
    abrirNovedades: vi.fn(),
    hayNovedadesNuevas: false,
}));

// #643: version fijada para que la etiqueta de la fila sea estable (v1.5.0).
vi.mock("@/lib/config", async (importOriginal) => ({
    ...(await importOriginal<typeof import("@/lib/config")>()),
    APP_VERSION: "1.5.0",
}));

const ETIQUETA_NOVEDADES = "Novedades, versión v1.5.0";

let mockPushEnv: {
    platform: "ios-safari" | "ios-other-browser" | "android" | "desktop";
    installed: boolean;
    permission: "default" | "granted" | "denied" | "unsupported";
} = { platform: "desktop", installed: false, permission: "unsupported" };

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({
        user: {
            id: "manager-id",
            email: "luis@vesotel.com",
            firstName: "Luis",
            role: "user",
            isPlatformAdmin: false,
            isImpersonated: false,
            activeRole: "manager",
            activeCompanyId: "company-id",
        },
        loading: false,
        logout: mocks.logout,
        stopImpersonation: mocks.stopImpersonation,
    }),
}));

vi.mock("@/lib/api/companies", () => ({
    getMyCompanies: vi.fn(async () => []),
}));

vi.mock("@/components/support/support-report-context", () => ({
    useSupportReport: () => ({ openSupportReport: mocks.openSupportReport }),
}));

// Issue #614: la fila Novedades llama a abrirNovedades del contexto.
vi.mock("@/context/NovedadesContext", () => ({
    useNovedades: () => ({ abrirNovedades: mocks.abrirNovedades, hayNovedadesNuevas: mocks.hayNovedadesNuevas }),
}));

vi.mock("@/components/help/tutorial", () => ({
    useTutorial: () => ({ start: mocks.startTutorial, startAtStep: mocks.startTutorialAtStep }),
}));

vi.mock("@/lib/push-platform", () => ({
    detectPushEnvironment: () => mockPushEnv,
}));

vi.mock("@/components/auth/scope-selection-dialog", () => ({
    ScopeSelectionDialog: () => null,
}));

const ITEMS: MoreSheetItem[] = [{ href: "/dashboard-extra", label: "Calendario extra", icon: Home }];

function renderSheet(onOpenChange = vi.fn()) {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
    });
    render(
        <QueryClientProvider client={queryClient}>
            <MoreSheet open={true} onOpenChange={onOpenChange} items={ITEMS} />
        </QueryClientProvider>,
    );
    return { onOpenChange };
}

function group(name: string): HTMLElement {
    return screen.getByRole("group", { name });
}

describe("MoreSheet: agrupacion de entradas (#327)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockPushEnv = { platform: "desktop", installed: false, permission: "unsupported" };
    });

    // Issue #327: el grupo Cuenta reune el perfil.
    it("el grupo Cuenta contiene Perfil (enlace a /profile)", () => {
        renderSheet();

        expect(within(group("Cuenta")).getByRole("link", { name: "Perfil" })).toHaveAttribute("href", "/profile");
    });

    // Issue #625: el grupo se llama "Ayuda y novedades" y su primera fila es Tutorial (antes Ayuda).
    it("el grupo Ayuda y novedades contiene Tutorial y Soporte", () => {
        renderSheet();

        const ayuda = group("Ayuda y novedades");
        expect(within(ayuda).getByRole("button", { name: "Tutorial" })).toBeInTheDocument();
        expect(within(ayuda).getByRole("button", { name: "Soporte" })).toBeInTheDocument();
    });

    // Issue #614: la fila Novedades va en el grupo Ayuda y novedades, entre Tutorial y Soporte.
    // #643: el texto de la fila incluye la version, asi que se localiza por su inicio.
    it("el grupo Ayuda y novedades contiene Novedades entre Tutorial y Soporte", () => {
        renderSheet();

        const textos = within(group("Ayuda y novedades"))
            .getAllByRole("button")
            .map((el) => el.textContent?.trim() ?? "");
        const posTutorial = textos.findIndex((t) => t.startsWith("Tutorial"));
        const posNovedades = textos.findIndex((t) => t.startsWith("Novedades"));
        const posSoporte = textos.findIndex((t) => t.startsWith("Soporte"));

        expect(posNovedades).toBeGreaterThanOrEqual(0);
        expect(posTutorial).toBeLessThan(posNovedades);
        expect(posNovedades).toBeLessThan(posSoporte);
    });

    // #643: la fila Novedades muestra la version a la derecha, con el punto de novedades.
    it("la fila Novedades muestra la version a la derecha", () => {
        renderSheet();

        const fila = within(group("Ayuda y novedades")).getByRole("button", { name: ETIQUETA_NOVEDADES });
        expect(within(fila).getByTestId("app-version")).toHaveTextContent(/^v1\.5\.0$/);
        expect(within(fila).queryByRole("button")).not.toBeInTheDocument();
    });

    // #643: sin novedades nuevas la fila no pinta el punto y su nombre no lo anuncia.
    it("sin novedades nuevas la fila no muestra el punto y su nombre no anuncia novedades", () => {
        mocks.hayNovedadesNuevas = false;
        renderSheet();

        const fila = within(group("Ayuda y novedades")).getByRole("button", { name: ETIQUETA_NOVEDADES });
        expect(within(fila).queryByTestId("novedades-punto")).not.toBeInTheDocument();
    });

    // #643: con novedades sin ver el nombre accesible anade el aviso y se pinta el punto.
    it("con novedades nuevas la fila anuncia 'hay novedades nuevas' y muestra el punto", () => {
        mocks.hayNovedadesNuevas = true;
        try {
            renderSheet();

            const fila = within(group("Ayuda y novedades")).getByRole("button", {
                name: `${ETIQUETA_NOVEDADES}, hay novedades nuevas`,
            });
            expect(within(fila).getByTestId("novedades-punto")).toBeInTheDocument();
        } finally {
            mocks.hayNovedadesNuevas = false;
        }
    });

    // Issue #625: no queda ninguna fila llamada Ayuda; el grupo ya no se titula solo Ayuda.
    it("no muestra ningun boton llamado Ayuda", () => {
        renderSheet();

        expect(screen.queryByRole("button", { name: "Ayuda" })).not.toBeInTheDocument();
        expect(screen.queryByRole("group", { name: "Ayuda" })).not.toBeInTheDocument();
    });

    // Issue #557: filas movidas al perfil y al boton flotante de ayuda.
    // Issue #642: la fila de cambio de empresa se llama "Cambiar de empresa"; ambos nombres deben seguir fuera de la hoja.
    it.each(["Cambiar contexto", "Cambiar de empresa", "Asistente", "WhatsApp", "Información legal"])(
        "ya no muestra la fila %s",
        (name) => {
            renderSheet();

            expect(screen.queryByRole("link", { name })).not.toBeInTheDocument();
            expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
        },
    );

    // Issue #557: trabajador (4 secciones) y gestor con todos los modulos (7) caben sin scroll.
    // Issue #614: la fila Novedades sube el limite de 12 a 13 (el recuento incluye el boton Cerrar).
    it.each([4, 7])("con %i secciones la hoja tiene como mucho 13 filas", (count) => {
        const items = Array.from({ length: count }, (_, i) => ({
            href: `/seccion-${i}`,
            label: `Seccion ${i}`,
            icon: Home,
        }));
        const queryClient = new QueryClient();
        render(
            <QueryClientProvider client={queryClient}>
                <MoreSheet open={true} onOpenChange={vi.fn()} items={items} />
            </QueryClientProvider>,
        );

        const dialog = screen.getByRole("dialog");
        const rows = within(dialog).queryAllByRole("link").length +
            within(dialog).queryAllByRole("button").filter((b) => b.className.includes("min-h-11")).length;
        expect(rows).toBeLessThanOrEqual(13);
    });

    // Issue #327: el grupo Sesión contiene solo Cerrar sesión.
    it("el grupo Sesión contiene solo Cerrar sesión", () => {
        renderSheet();

        const sesion = group("Sesión");
        const controls = within(sesion).queryAllByRole("button").concat(within(sesion).queryAllByRole("link"));
        expect(controls.map((el) => el.textContent?.trim())).toEqual(["Cerrar sesión"]);
    });

    // Issue #327: los items recibidos se muestran como enlaces con su etiqueta.
    it("muestra los items recibidos como enlaces con su label", () => {
        renderSheet();

        expect(screen.getByRole("link", { name: "Calendario extra" })).toHaveAttribute("href", "/dashboard-extra");
    });
});

describe("MoreSheet: acciones (#327)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockPushEnv = { platform: "desktop", installed: false, permission: "unsupported" };
    });

    // Issue #625: la fila Tutorial (antes Ayuda) cierra la hoja y llama a start del tutorial.
    it("pulsar Tutorial cierra la hoja y llama a start del tutorial", async () => {
        const { onOpenChange } = renderSheet();

        fireEvent.click(within(group("Ayuda y novedades")).getByRole("button", { name: "Tutorial" }));

        expect(onOpenChange).toHaveBeenCalledWith(false);
        await waitFor(() => expect(mocks.startTutorial).toHaveBeenCalledTimes(1));
    });

    // Issue #327: Soporte abre el formulario de soporte.
    it("pulsar Soporte llama a openSupportReport", () => {
        renderSheet();

        fireEvent.click(within(group("Ayuda y novedades")).getByRole("button", { name: "Soporte" }));

        expect(mocks.openSupportReport).toHaveBeenCalledTimes(1);
    });

    // Issue #614: Novedades cierra la hoja y abre las novedades tras un setTimeout(0).
    it("pulsar Novedades cierra la hoja y abre las novedades", () => {
        vi.useFakeTimers();
        try {
            const { onOpenChange } = renderSheet();

            fireEvent.click(within(group("Ayuda y novedades")).getByRole("button", { name: ETIQUETA_NOVEDADES }));

            expect(onOpenChange).toHaveBeenCalledWith(false);
            act(() => {
                vi.runAllTimers();
            });
            expect(mocks.abrirNovedades).toHaveBeenCalledTimes(1);
        } finally {
            vi.useRealTimers();
        }
    });

    // Issue #327: Cerrar sesión cierra la sesion y se muestra en rojo.
    it("pulsar Cerrar sesión llama a logout y usa el estilo de peligro", () => {
        renderSheet();

        const cerrar = within(group("Sesión")).getByRole("button", { name: "Cerrar sesión" });
        expect(cerrar.className).toContain("text-red-600");
        expect(cerrar.className).not.toContain("text-slate-700");

        fireEvent.click(cerrar);

        expect(mocks.logout).toHaveBeenCalledTimes(1);
    });
});

describe("MoreSheet: objetivos tactiles (#327)", () => {
    beforeEach(() => {
        mockPushEnv = { platform: "desktop", installed: false, permission: "unsupported" };
    });

    // Issue #327: cada entrada de los grupos tiene al menos 44 px de altura (min-h-11).
    it("cada enlace y boton de los grupos tiene la clase min-h-11", () => {
        renderSheet();

        const entries = ["Cuenta", "Ayuda y novedades", "Sesión"].flatMap((name) => {
            const scope = group(name);
            return [...within(scope).queryAllByRole("link"), ...within(scope).queryAllByRole("button")];
        });

        expect(entries.length).toBeGreaterThan(0);
        for (const entry of entries) {
            expect(entry.className).toContain("min-h-11");
        }
    });
});

describe("MoreSheet: boton Instalar en iPhone (#363)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockPushEnv = { platform: "desktop", installed: false, permission: "unsupported" };
    });

    it("muestra el boton en el grupo Ayuda y novedades cuando es ios-safari sin instalar y cumple min-h-11", () => {
        mockPushEnv = { platform: "ios-safari", installed: false, permission: "default" };
        renderSheet();

        const btn = within(group("Ayuda y novedades")).getByRole("button", { name: "Instalar en iPhone" });
        expect(btn).toBeInTheDocument();
        expect(btn.className).toContain("min-h-11");
    });

    it("muestra el boton en el grupo Ayuda y novedades cuando es ios-other-browser sin instalar", () => {
        mockPushEnv = { platform: "ios-other-browser", installed: false, permission: "unsupported" };
        renderSheet();

        expect(within(group("Ayuda y novedades")).getByRole("button", { name: "Instalar en iPhone" })).toBeInTheDocument();
    });

    it.each([
        ["ios-safari instalado", { platform: "ios-safari" as const, installed: true }],
        ["ios-other-browser instalado", { platform: "ios-other-browser" as const, installed: true }],
        ["android", { platform: "android" as const, installed: false }],
        ["desktop", { platform: "desktop" as const, installed: false }],
    ])("oculta el boton en %s", (_label, env) => {
        mockPushEnv = { ...env, permission: "unsupported" };
        renderSheet();

        expect(within(group("Ayuda y novedades")).queryByRole("button", { name: "Instalar en iPhone" })).not.toBeInTheDocument();
    });

    it("pulsar Instalar en iPhone cierra la hoja y abre el tutorial en el paso de instalacion", async () => {
        mockPushEnv = { platform: "ios-safari", installed: false, permission: "default" };
        const { onOpenChange } = renderSheet();

        fireEvent.click(within(group("Ayuda y novedades")).getByRole("button", { name: "Instalar en iPhone" }));

        expect(onOpenChange).toHaveBeenCalledWith(false);
        await waitFor(() => expect(mocks.startTutorialAtStep).toHaveBeenCalledWith(INSTALL_IPHONE_STEP_ID));
        expect(mocks.startTutorial).not.toHaveBeenCalled();
    });
});

// Issue #532: la hoja Mas se cierra deslizando hacia abajo sobre su contenido.
// Mismo criterio que la hoja inferior de Sheet: 100 px lentos o 40 px rapidos cierran.
describe("MoreSheet: deslizar para cerrar (#532)", () => {
    type Punto = { clientX: number; clientY: number };

    function disparar(objetivo: Element, tipo: "touchstart" | "touchmove" | "touchend", touches: Punto[], timeStamp: number, cambiados: Punto[] = touches) {
        const evento = new Event(tipo, { bubbles: true, cancelable: true });
        Object.defineProperty(evento, "touches", { value: touches });
        Object.defineProperty(evento, "changedTouches", { value: cambiados });
        Object.defineProperty(evento, "timeStamp", { value: timeStamp });
        act(() => {
            objetivo.dispatchEvent(evento);
        });
    }

    // Gesto de un dedo vertical desde y=300 hasta endY en `duracion` ms.
    function deslizar(objetivo: Element, endY: number, duracion: number) {
        const t0 = 1000;
        disparar(objetivo, "touchstart", [{ clientX: 100, clientY: 300 }], t0);
        disparar(objetivo, "touchmove", [{ clientX: 100, clientY: endY }], t0 + duracion / 2);
        disparar(objetivo, "touchend", [], t0 + duracion, [{ clientX: 100, clientY: endY }]);
    }

    // Issue #532: arrastre lento de 120 px hacia abajo cierra la hoja Mas.
    it("deslizar 120 px hacia abajo de forma lenta llama a onOpenChange(false)", () => {
        const { onOpenChange } = renderSheet();

        deslizar(screen.getByRole("dialog"), 420, 500);

        expect(onOpenChange).toHaveBeenCalledWith(false);
    });

    // Issue #532: un gesto corto y lento (30 px) no cierra la hoja Mas.
    it("un gesto de 30 px lento no cierra la hoja Mas", () => {
        const { onOpenChange } = renderSheet();

        deslizar(screen.getByRole("dialog"), 330, 400);

        expect(onOpenChange).not.toHaveBeenCalled();
    });
});
