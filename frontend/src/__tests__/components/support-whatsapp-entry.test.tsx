// Issue #497: acceso "WhatsApp" junto a "Soporte" en el sidebar de escritorio
// y en el drawer movil (boton hamburguesa del header).
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { WHATSAPP_NUMBER } from "@/lib/landing-contact";

const fixtures = vi.hoisted(() => ({
    userId: crypto.randomUUID(),
    activeCompanyId: crypto.randomUUID(),
    otherCompanyId: crypto.randomUUID(),
    email: `${crypto.randomUUID()}@example.com`,
}));

vi.mock("next/navigation", () => ({
    usePathname: () => "/dashboard",
    useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({
        user: {
            id: fixtures.userId,
            email: fixtures.email,
            firstName: "Ana",
            lastName: "Pérez",
            role: "user",
            isPlatformAdmin: false,
            isImpersonated: false,
            activeRole: "manager",
            activeCompanyId: fixtures.activeCompanyId,
        },
        loading: false,
        logout: vi.fn(),
        stopImpersonation: vi.fn(),
    }),
}));

vi.mock("@/lib/api/companies", () => ({
    getMyCompanies: vi.fn(async () => [
        { id: fixtures.otherCompanyId, name: "Escuela Otra", role: "manager" },
        { id: fixtures.activeCompanyId, name: "Escuela Sierra", role: "manager" },
    ]),
}));

vi.mock("@/components/auth/scope-selection-dialog", () => ({
    ScopeSelectionDialog: () => null,
}));

vi.mock("@/components/support/support-report-context", () => ({
    useSupportReport: () => ({ openSupportReport: vi.fn() }),
}));

import { Sidebar, SidebarProvider } from "@/components/ui/sidebar";

const EXPECTED_URL = `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(
    "Hola, necesito ayuda con Vesotel Jornadas. Soy Ana Pérez de Escuela Sierra.",
)}`;

function renderSidebar() {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
        <QueryClientProvider client={queryClient}>
            <SidebarProvider>
                <Sidebar navGroups={[]} />
            </SidebarProvider>
        </QueryClientProvider>,
    );
}

function openDrawer(): HTMLElement {
    const header = document.querySelector("div.md\\:hidden") as HTMLElement;
    expect(header).not.toBeNull();
    fireEvent.click(within(header).getByRole("button"));
    return screen.getByRole("heading", { name: "Menú" }).closest("div.fixed") as HTMLElement;
}

describe("Sidebar de escritorio: acceso WhatsApp (#497)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    // Issue #497: el enlace WhatsApp va justo despues de Soporte.
    it("muestra WhatsApp despues de Soporte", () => {
        renderSidebar();

        const soporte = screen.getByRole("button", { name: "Soporte" });
        const whatsapp = screen.getByRole("link", { name: "WhatsApp" });
        expect(soporte.compareDocumentPosition(whatsapp) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    });

    // Issue #497: aria-label "WhatsApp" para que el nombre sea accesible aunque el sidebar este colapsado.
    it("el enlace tiene aria-label WhatsApp, target, rel y clase ph-no-capture", () => {
        renderSidebar();

        const whatsapp = screen.getByRole("link", { name: "WhatsApp" });
        expect(whatsapp).toHaveAttribute("aria-label", "WhatsApp");
        expect(whatsapp).toHaveAttribute("target", "_blank");
        expect(whatsapp).toHaveAttribute("rel", "noopener noreferrer");
        expect(whatsapp).toHaveClass("ph-no-capture");
    });

    // Issue #497: la URL usa la empresa activa y el mensaje sin correo ni ids.
    it("el href es la URL de wa.me con nombre y empresa activa", async () => {
        renderSidebar();

        const whatsapp = screen.getByRole("link", { name: "WhatsApp" });
        await waitFor(() => expect(whatsapp).toHaveAttribute("href", EXPECTED_URL));
        const decoded = decodeURIComponent(whatsapp.getAttribute("href")!.split("?text=")[1]);
        expect(decoded).not.toContain(fixtures.email);
        expect(decoded).not.toContain(fixtures.userId);
        expect(decoded).not.toContain(fixtures.activeCompanyId);
    });
});

describe("Drawer movil: acceso WhatsApp (#497)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    // Issue #497: en el drawer WhatsApp va justo despues de Soporte.
    it("el drawer muestra WhatsApp despues de Soporte", () => {
        renderSidebar();
        const drawer = openDrawer();

        const soporte = within(drawer).getByRole("button", { name: "Soporte" });
        const whatsapp = within(drawer).getByRole("link", { name: "WhatsApp" });
        expect(soporte.compareDocumentPosition(whatsapp) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    });

    // Issue #497: el enlace del drawer abre WhatsApp en pestana nueva con rel seguro y clase ph-no-capture.
    it("el enlace del drawer tiene href, target, rel y clase ph-no-capture", async () => {
        renderSidebar();
        const drawer = openDrawer();

        const whatsapp = within(drawer).getByRole("link", { name: "WhatsApp" });
        expect(whatsapp).toHaveAttribute("target", "_blank");
        expect(whatsapp).toHaveAttribute("rel", "noopener noreferrer");
        expect(whatsapp).toHaveClass("ph-no-capture");
        await waitFor(() => expect(whatsapp).toHaveAttribute("href", EXPECTED_URL));
    });
});
