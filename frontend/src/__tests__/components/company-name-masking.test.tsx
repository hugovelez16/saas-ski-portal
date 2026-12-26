import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// #485: PostHog enmascara el texto de los elementos con data-sensitive (o descendientes).
// El nombre de la empresa no puede aparecer en claro en las grabaciones.
const MASK_SELECTOR = "[data-sensitive]";

const COMPANY_A = { id: "company-a", name: "Escuela Alfa", role: "manager", isActive: true };
const COMPANY_B = { id: "company-b", name: "Escuela Beta", role: "worker", isActive: true };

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

import { CompanySwitcher } from "@/components/company-switcher";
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

function expectMasked(el: Element) {
    expect(el.closest(MASK_SELECTOR)).not.toBeNull();
}

describe("CompanySwitcher: enmascarado del nombre de empresa (#485)", () => {
    beforeEach(() => {
        pathnameState.current = "/dashboard";
        switchScopeMock.mockClear();
        setAuth(COMPANY_A.id);
    });

    // #485: el nombre de la empresa seleccionada en el trigger queda enmascarado.
    it("el nombre de la empresa seleccionada en el trigger queda dentro de data-sensitive", () => {
        render(<CompanySwitcher companies={[COMPANY_A, COMPANY_B]} />);

        const trigger = screen.getByRole("button");
        const name = within(trigger).getByText(COMPANY_A.name);
        expectMasked(name);
    });

    // #485: cada opcion de empresa del desplegable queda enmascarada.
    it("el nombre de cada opcion de empresa queda dentro de data-sensitive", () => {
        render(<CompanySwitcher companies={[COMPANY_A, COMPANY_B]} />);

        const optionA = screen.getByRole("option", { name: /Escuela Alfa/ });
        const optionB = screen.getByRole("option", { name: /Escuela Beta/ });

        expectMasked(within(optionA).getByText(COMPANY_A.name));
        expectMasked(within(optionB).getByText(COMPANY_B.name));
    });
});

describe("Sidebar: enmascarado del nombre de empresa (#485)", () => {
    const companies = [COMPANY_A, COMPANY_B];

    function renderSidebar(navGroups: NavGroup[]) {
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

    const navGroups: NavGroup[] = [
        {
            label: COMPANY_A.name,
            sensitiveLabel: true,
            items: [{ href: "/dashboard", label: "Inicio", icon: Building2 }],
        },
        {
            label: "General",
            items: [{ href: "/profile", label: "Perfil", icon: Building2 }],
        },
    ];

    beforeEach(() => {
        pathnameState.current = "/dashboard";
        switchScopeMock.mockClear();
        setAuth(COMPANY_A.id);
        getMyCompaniesMock.mockReset();
        getMyCompaniesMock.mockResolvedValue(companies);
    });

    // #485: el boton Cambiar Contexto (escritorio) muestra el nombre de la empresa enmascarado.
    it("el nombre de la empresa activa en Cambiar Contexto (escritorio) queda dentro de data-sensitive", async () => {
        renderSidebar(navGroups);

        const desktopName = await waitFor(() => {
            const el = screen.getAllByText(/Escuela Alfa •/)[0];
            expect(el).toBeTruthy();
            return el;
        });
        expectMasked(desktopName);
    });

    // #485: el menu movil (drawer) tambien muestra el nombre de la empresa activa enmascarado.
    it("el nombre de la empresa activa en Cambiar Contexto (menu movil) queda dentro de data-sensitive", async () => {
        const { container } = renderSidebar(navGroups);

        await waitFor(() => expect(screen.getAllByText(/Escuela Alfa •/).length).toBeGreaterThan(0));

        const menuToggle = container.querySelector("div.md\\:hidden button");
        expect(menuToggle).not.toBeNull();
        fireEvent.click(menuToggle!);

        await waitFor(() => expect(screen.getAllByText(/Escuela Alfa •/).length).toBeGreaterThanOrEqual(2));

        const mobileName = screen.getAllByText(/Escuela Alfa •/)[1];
        expectMasked(mobileName);
    });

    // #485: la etiqueta de grupo que es el nombre de la empresa (sensitiveLabel: true) queda enmascarada.
    it("la etiqueta de grupo con sensitiveLabel queda dentro de data-sensitive", async () => {
        renderSidebar(navGroups);

        const groupLabel = await waitFor(() => {
            const matches = screen.getAllByText(COMPANY_A.name, { exact: true });
            expect(matches.length).toBeGreaterThan(0);
            return matches[0];
        });
        expectMasked(groupLabel);
    });

    // #485 (control negativo): una etiqueta de grupo sin sensitiveLabel no se enmascara.
    it("una etiqueta de grupo sin sensitiveLabel no queda enmascarada", async () => {
        renderSidebar(navGroups);

        const generalLabel = await waitFor(() => {
            const matches = screen.getAllByText("General", { exact: true });
            expect(matches.length).toBeGreaterThan(0);
            return matches[0];
        });
        expect(generalLabel.closest(MASK_SELECTOR)).toBeNull();
    });
});
