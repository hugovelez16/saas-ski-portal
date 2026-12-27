import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Issue #642: el boton de cambio de contexto del menu lateral pasa a llamarse "Cambiar de empresa"
// en escritorio y en el cajon movil, con el mismo texto en title y aria-label.
const COMPANY_A = { id: "company-a", name: "Escuela Alfa", role: "manager", isActive: true };
const COMPANY_B = { id: "company-b", name: "Escuela Beta", role: "worker", isActive: true };
const TEXTO_BOTON = "Cambiar de empresa";

const { authState, pathnameState, switchScopeMock, getMyCompaniesMock } = vi.hoisted(() => ({
    authState: { current: null as any },
    pathnameState: { current: "/dashboard" },
    switchScopeMock: vi.fn(),
    getMyCompaniesMock: vi.fn(),
}));

vi.mock("next/navigation", () => ({
    usePathname: () => pathnameState.current,
    useSearchParams: () => new URLSearchParams(),
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => authState.current,
}));

vi.mock("@/lib/api/companies", () => ({
    getMyCompanies: getMyCompaniesMock,
}));

vi.mock("@/components/auth/scope-selection-dialog", () => ({
    ScopeSelectionDialog: () => null,
}));

vi.mock("@/components/support/support-report-context", () => ({
    useSupportReport: () => ({ openSupportReport: vi.fn() }),
}));

// Select de Radix sin portal ni estado abierto: se renderiza todo en linea.
vi.mock("@/components/ui/select", () => {
    const Passthrough = ({ children }: any) => <>{children}</>;
    return {
        Select: ({ children }: any) => <div>{children}</div>,
        SelectTrigger: ({ children }: any) => <button type="button">{children}</button>,
        SelectContent: ({ children }: any) => <div>{children}</div>,
        SelectItem: ({ value, children }: any) => <div role="option" data-value={value}>{children}</div>,
        SelectGroup: Passthrough,
        SelectLabel: Passthrough,
        SelectSeparator: () => null,
        SelectValue: () => null,
    };
});

import { Sidebar, SidebarProvider, type NavGroup } from "@/components/ui/sidebar";
import { Building2 } from "lucide-react";

function setAuth(activeCompanyId: string | null) {
    authState.current = {
        user: {
            firstName: "Ana",
            email: "ana@example.test",
            role: "manager",
            activeRole: "manager",
            activeCompanyId,
            isPlatformAdmin: false,
            isImpersonated: false,
        },
        switchScope: switchScopeMock,
        logout: vi.fn(),
        stopImpersonation: vi.fn(),
    };
}

describe("Sidebar: boton Cambiar de empresa (#642)", () => {
    const navGroups: NavGroup[] = [
        {
            label: "General",
            items: [{ href: "/profile", label: "Perfil", icon: Building2 }],
        },
    ];

    function renderSidebar() {
        const queryClient = new QueryClient({
            defaultOptions: { queries: { retry: false } },
        });
        return render(
            <QueryClientProvider client={queryClient}>
                <SidebarProvider>
                    <Sidebar navGroups={navGroups} />
                </SidebarProvider>
            </QueryClientProvider>,
        );
    }

    beforeEach(() => {
        pathnameState.current = "/dashboard";
        switchScopeMock.mockClear();
        setAuth(COMPANY_A.id);
        getMyCompaniesMock.mockReset();
        getMyCompaniesMock.mockResolvedValue([COMPANY_A, COMPANY_B]);
    });

    // Issue #642: escritorio muestra el texto "Cambiar de empresa" como nombre accesible, title y aria-label.
    it("el boton de escritorio tiene texto, title y aria-label Cambiar de empresa", async () => {
        renderSidebar();

        const button = await screen.findByRole("button", { name: TEXTO_BOTON });
        expect(button).toHaveTextContent(TEXTO_BOTON);
        expect(button).toHaveAttribute("title", TEXTO_BOTON);
        expect(button).toHaveAttribute("aria-label", TEXTO_BOTON);
    });

    // Issue #642: el cajon movil usa el mismo texto, title y aria-label que el boton de escritorio.
    it("el boton del cajon movil tiene texto, title y aria-label Cambiar de empresa", async () => {
        const { container } = renderSidebar();

        await waitFor(() => expect(screen.getAllByText(/Escuela Alfa •/).length).toBeGreaterThan(0));
        const menuToggle = container.querySelector("div.md\\:hidden button");
        expect(menuToggle).not.toBeNull();
        fireEvent.click(menuToggle!);

        await waitFor(() =>
            expect(screen.getAllByRole("button", { name: TEXTO_BOTON }).length).toBeGreaterThanOrEqual(2),
        );
        for (const button of screen.getAllByRole("button", { name: TEXTO_BOTON })) {
            expect(button).toHaveTextContent(TEXTO_BOTON);
            expect(button).toHaveAttribute("title", TEXTO_BOTON);
            expect(button).toHaveAttribute("aria-label", TEXTO_BOTON);
        }
    });

    // Issue #642: el texto antiguo "Cambiar contexto" ya no aparece en el menu lateral.
    it("el menu lateral no muestra el texto antiguo Cambiar contexto", async () => {
        renderSidebar();

        await screen.findByRole("button", { name: TEXTO_BOTON });
        expect(screen.queryByText("Cambiar contexto")).toBeNull();
        expect(screen.queryByRole("button", { name: "Cambiar contexto" })).toBeNull();
    });
});
