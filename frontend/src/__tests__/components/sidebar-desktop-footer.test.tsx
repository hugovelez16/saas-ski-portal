// Issue #713: pie del menu lateral de escritorio (motion.aside de sidebar.tsx).
// Sin enlaces Asistente ni WhatsApp, orden fijo del pie y enlace legal en texto pequeno.
// El drawer movil no cambia y se cubre en support-whatsapp-entry.test.tsx.
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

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

function getAside(): HTMLElement {
    const aside = document.querySelector("aside");
    expect(aside).not.toBeNull();
    return aside as HTMLElement;
}

// Boton de contraer/expandir de la cabecera: sin nombre accesible, solo icono.
function getCollapseButton(aside: HTMLElement): HTMLElement {
    const button = within(aside)
        .getAllByRole("button")
        .find((b) => b.getAttribute("aria-label") === null && b.textContent === "" && b.querySelector("svg"));
    expect(button).toBeDefined();
    return button as HTMLElement;
}

function collapse(aside: HTMLElement) {
    fireEvent.click(getCollapseButton(aside));
}

// Elementos del pie en el orden esperado (issue #713, criterio 2).
function getFooterItems(aside: HTMLElement): HTMLElement[] {
    const profile = aside.querySelector('a[href="/profile"][data-tutorial="context"]') as HTMLElement | null;
    expect(profile).not.toBeNull();
    return [
        within(aside).getByRole("button", { name: "Cambiar de empresa" }),
        profile as HTMLElement,
        within(aside).getByRole("button", { name: "Tutorial" }),
        within(aside).getByRole("button", { name: /^Novedades/ }),
        within(aside).getByRole("button", { name: "Soporte" }),
        within(aside).getByRole("button", { name: "Cerrar sesión" }),
        within(aside).getByRole("link", { name: "Información legal" }),
    ];
}

describe("Sidebar de escritorio: sin Asistente ni WhatsApp (#713)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    // Issue #713, criterio 1: el pie de escritorio expandido no tiene enlace Asistente ni WhatsApp.
    it("expandido no muestra enlaces Asistente ni WhatsApp", () => {
        renderSidebar();
        const aside = getAside();

        expect(within(aside).queryByRole("link", { name: "Asistente" })).toBeNull();
        expect(within(aside).queryByRole("link", { name: "WhatsApp" })).toBeNull();
    });

    // Issue #713, criterio 1: contraido tampoco hay enlaces Asistente ni WhatsApp.
    it("contraido no muestra enlaces Asistente ni WhatsApp", () => {
        renderSidebar();
        const aside = getAside();
        collapse(aside);

        expect(within(aside).queryByRole("link", { name: "Asistente" })).toBeNull();
        expect(within(aside).queryByRole("link", { name: "WhatsApp" })).toBeNull();
    });
});

describe("Sidebar de escritorio: orden del pie (#713)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    // Issue #713, criterio 2: orden Cambiar de empresa, perfil, Tutorial, Novedades, Soporte, Cerrar sesion, Informacion legal.
    it("el pie sigue el orden acordado y Información legal va al final", async () => {
        renderSidebar();
        const aside = getAside();
        await waitFor(() => expect(within(aside).getByRole("button", { name: "Cambiar de empresa" })).toBeInTheDocument());

        const items = getFooterItems(aside);
        for (let i = 0; i < items.length - 1; i++) {
            const current = items[i];
            const next = items[i + 1];
            expect(current.compareDocumentPosition(next) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
        }
    });

    // Issue #713, criterio 2: el boton Novedades y el resto de botones del pie son botones, no enlaces.
    it("Tutorial, Novedades, Soporte y Cerrar sesión son botones", () => {
        renderSidebar();
        const aside = getAside();

        expect(within(aside).getByRole("button", { name: "Tutorial" })).toBeInTheDocument();
        expect(within(aside).getByRole("button", { name: /^Novedades/ })).toBeInTheDocument();
        expect(within(aside).getByRole("button", { name: "Soporte" })).toBeInTheDocument();
        expect(within(aside).getByRole("button", { name: "Cerrar sesión" })).toBeInTheDocument();
    });
});

describe("Sidebar de escritorio: enlace Información legal (#713)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    // Issue #713, criterio 3: el enlace legal apunta a /aviso-legal, sin icono y con title y aria-label.
    it("el enlace legal tiene href, title y aria-label, y no contiene svg", () => {
        renderSidebar();
        const legal = within(getAside()).getByRole("link", { name: "Información legal" });

        expect(legal).toHaveAttribute("href", "/aviso-legal");
        expect(legal).toHaveAttribute("title", "Información legal");
        expect(legal).toHaveAttribute("aria-label", "Información legal");
        expect(legal.querySelector("svg")).toBeNull();
    });

    // Issue #713, criterio 3: expandido el texto visible es "Información legal".
    it("expandido muestra el texto Información legal", () => {
        renderSidebar();
        const legal = within(getAside()).getByRole("link", { name: "Información legal" });

        expect(legal.textContent?.trim()).toBe("Información legal");
    });

    // Issue #713, criterio 3: contraido el texto visible es "Legal" y el nombre accesible no cambia.
    it("contraido muestra el texto Legal y conserva el nombre accesible", () => {
        renderSidebar();
        const aside = getAside();
        collapse(aside);

        const legal = within(aside).getByRole("link", { name: "Información legal" });
        expect(legal.textContent?.trim()).toBe("Legal");
        expect(legal).toHaveAttribute("href", "/aviso-legal");
        expect(legal.querySelector("svg")).toBeNull();
    });
});

describe("Sidebar de escritorio: enlace al perfil (#713)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    // Issue #713, criterio 4: el enlace al perfil conserva data-tutorial="context".
    it("el enlace al perfil conserva data-tutorial context", () => {
        renderSidebar();
        const aside = getAside();

        const profile = aside.querySelector('a[href="/profile"]');
        expect(profile).not.toBeNull();
        expect(profile).toHaveAttribute("data-tutorial", "context");
    });
});
