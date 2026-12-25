// Tests de la hoja "Más" del shell movil (#301, reorganizacion del menu #327).
// Las entradas se agrupan en Cuenta, Ayuda y Sesión; cada entrada es un objetivo
// tactil de al menos 44 px (min-h-11).

import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within, fireEvent, waitFor } from "@testing-library/react";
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
}));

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

    // Issue #327: el grupo Cuenta reune perfil y cambio de contexto.
    it("el grupo Cuenta contiene Perfil (enlace a /profile) y Cambiar contexto", () => {
        renderSheet();

        const cuenta = group("Cuenta");
        expect(within(cuenta).getByRole("link", { name: "Perfil" })).toHaveAttribute("href", "/profile");
        expect(within(cuenta).getByRole("button", { name: "Cambiar contexto" })).toBeInTheDocument();
    });

    // Issue #327: el grupo Ayuda reune ayuda, asistente, soporte e informacion legal.
    it("el grupo Ayuda contiene Ayuda, Asistente, Soporte e Información legal", () => {
        renderSheet();

        const ayuda = group("Ayuda");
        expect(within(ayuda).getByRole("button", { name: "Ayuda" })).toBeInTheDocument();
        expect(within(ayuda).getByRole("link", { name: "Asistente" })).toBeInTheDocument();
        expect(within(ayuda).getByRole("button", { name: "Soporte" })).toBeInTheDocument();
        expect(within(ayuda).getByRole("link", { name: "Información legal" })).toHaveAttribute("href", "/aviso-legal");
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

    // Issue #327: Ayuda es un boton que lanza el tutorial, no un enlace.
    it("pulsar Ayuda cierra la hoja y lanza el tutorial", async () => {
        const { onOpenChange } = renderSheet();

        fireEvent.click(within(group("Ayuda")).getByRole("button", { name: "Ayuda" }));

        expect(onOpenChange).toHaveBeenCalledWith(false);
        await waitFor(() => expect(mocks.startTutorial).toHaveBeenCalledTimes(1));
    });

    // Issue #327: Asistente es un enlace a /help y no lanza el tutorial.
    it("Asistente es un enlace a /help y no lanza el tutorial", async () => {
        renderSheet();

        const asistente = within(group("Ayuda")).getByRole("link", { name: "Asistente" });
        expect(asistente).toHaveAttribute("href", "/help");

        fireEvent.click(asistente);
        await new Promise((resolve) => setTimeout(resolve, 20));
        expect(mocks.startTutorial).not.toHaveBeenCalled();
    });

    // Issue #327: Soporte abre el formulario de soporte.
    it("pulsar Soporte llama a openSupportReport", () => {
        renderSheet();

        fireEvent.click(within(group("Ayuda")).getByRole("button", { name: "Soporte" }));

        expect(mocks.openSupportReport).toHaveBeenCalledTimes(1);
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

        const entries = ["Cuenta", "Ayuda", "Sesión"].flatMap((name) => {
            const scope = group(name);
            return [...within(scope).queryAllByRole("link"), ...within(scope).queryAllByRole("button")];
        });

        expect(entries.length).toBeGreaterThan(0);
        for (const entry of entries) {
            expect(entry.className).toContain("min-h-11");
        }
    });
});

// Issue #497: acceso WhatsApp de soporte en el grupo Ayuda, justo despues de Soporte.
describe("MoreSheet: acceso WhatsApp de soporte (#497)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockPushEnv = { platform: "desktop", installed: false, permission: "unsupported" };
    });

    it("el grupo Ayuda muestra WhatsApp justo despues de Soporte", () => {
        renderSheet();

        const ayuda = group("Ayuda");
        const soporte = within(ayuda).getByRole("button", { name: "Soporte" });
        const whatsapp = within(ayuda).getByRole("link", { name: "WhatsApp" });
        expect(soporte.compareDocumentPosition(whatsapp) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    });

    it("el enlace WhatsApp usa wa.me con el nombre del usuario, target, rel, clase ph-no-capture y min-h-11", () => {
        renderSheet();

        const link = within(group("Ayuda")).getByRole("link", { name: "WhatsApp" });
        // Usuario de prueba sin apellido y sin empresas cargadas: el mensaje solo lleva el nombre.
        const message = "Hola, necesito ayuda con Vesotel Jornadas. Soy Luis.";
        expect(link).toHaveAttribute("href", `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(message)}`);
        expect(link).toHaveAttribute("target", "_blank");
        expect(link).toHaveAttribute("rel", "noopener noreferrer");
        expect(link).toHaveClass("ph-no-capture");
        expect(link.className).toContain("min-h-11");
    });
});

describe("MoreSheet: boton Instalar en iPhone (#363)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockPushEnv = { platform: "desktop", installed: false, permission: "unsupported" };
    });

    it("muestra el boton en el grupo Ayuda cuando es ios-safari sin instalar y cumple min-h-11", () => {
        mockPushEnv = { platform: "ios-safari", installed: false, permission: "default" };
        renderSheet();

        const btn = within(group("Ayuda")).getByRole("button", { name: "Instalar en iPhone" });
        expect(btn).toBeInTheDocument();
        expect(btn.className).toContain("min-h-11");
    });

    it("muestra el boton en el grupo Ayuda cuando es ios-other-browser sin instalar", () => {
        mockPushEnv = { platform: "ios-other-browser", installed: false, permission: "unsupported" };
        renderSheet();

        expect(within(group("Ayuda")).getByRole("button", { name: "Instalar en iPhone" })).toBeInTheDocument();
    });

    it.each([
        ["ios-safari instalado", { platform: "ios-safari" as const, installed: true }],
        ["ios-other-browser instalado", { platform: "ios-other-browser" as const, installed: true }],
        ["android", { platform: "android" as const, installed: false }],
        ["desktop", { platform: "desktop" as const, installed: false }],
    ])("oculta el boton en %s", (_label, env) => {
        mockPushEnv = { ...env, permission: "unsupported" };
        renderSheet();

        expect(within(group("Ayuda")).queryByRole("button", { name: "Instalar en iPhone" })).not.toBeInTheDocument();
    });

    it("pulsar Instalar en iPhone cierra la hoja y abre el tutorial en el paso de instalacion", async () => {
        mockPushEnv = { platform: "ios-safari", installed: false, permission: "default" };
        const { onOpenChange } = renderSheet();

        fireEvent.click(within(group("Ayuda")).getByRole("button", { name: "Instalar en iPhone" }));

        expect(onOpenChange).toHaveBeenCalledWith(false);
        await waitFor(() => expect(mocks.startTutorialAtStep).toHaveBeenCalledWith(INSTALL_IPHONE_STEP_ID));
        expect(mocks.startTutorial).not.toHaveBeenCalled();
    });
});
