import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import UserDetailPage from "@/app/(app)/admin/users/[userId]/page";

// La mutacion de rol vive en CompanyMemberConfigCard (no exportado): se monta la pagina entera.
// jsdom no implementa ResizeObserver, que usan los componentes Radix (Switch).
class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const { mockGetUser, mockGetUserCompanies, mockUpdateMemberRole, mockUpdateMemberRates, mockUpdateMemberStatus, mockToast } =
    vi.hoisted(() => ({
        mockGetUser: vi.fn(),
        mockGetUserCompanies: vi.fn(),
        mockUpdateMemberRole: vi.fn(),
        mockUpdateMemberRates: vi.fn(),
        mockUpdateMemberStatus: vi.fn(),
        mockToast: vi.fn(),
    }));

vi.mock("next/navigation", () => ({
    useParams: () => ({ userId: "u-1" }),
    useRouter: () => ({ push: vi.fn(), back: vi.fn() }),
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: mockToast }),
}));

vi.mock("@/lib/api/users", () => ({
    getUser: (...args: any[]) => mockGetUser(...args),
    getUserCompanies: (...args: any[]) => mockGetUserCompanies(...args),
}));

vi.mock("@/lib/api/companies", () => ({
    updateMemberRates: (...args: any[]) => mockUpdateMemberRates(...args),
    updateMemberRole: (...args: any[]) => mockUpdateMemberRole(...args),
    updateMemberStatus: (...args: any[]) => mockUpdateMemberStatus(...args),
}));

vi.mock("@/lib/api/v2/work-log-queries", () => ({
    getWorkLogsPage: vi.fn().mockResolvedValue({ items: [], total: 0 }),
}));

vi.mock("@/lib/api/v2/work-logs", () => ({
    deleteWorkLog: vi.fn(),
}));

// Componentes pesados sin relacion con el cambio de rol.
vi.mock("@/components/work-log/work-logs-table", () => ({ WorkLogsTable: () => null }));
vi.mock("@/components/admin/user-edit-dialog", () => ({ UserEditDialog: () => null }));
vi.mock("@/components/work-log/user-dialog", () => ({ UserCreateWorkLogDialog: () => null }));
vi.mock("@/components/admin/tax-overrides-fields", () => ({
    TaxOverridesFields: () => null,
    compactTaxOverrides: (value: any) => value,
    exceedsMaxTaxSum: () => false,
}));

// Stub nativo del Select de shadcn: el Select de Radix no es fiable en jsdom.
vi.mock("@/components/ui/select", () => {
    const Select = ({ onValueChange, value, defaultValue, children }: any) => (
        <select
            role="combobox"
            value={value}
            defaultValue={value === undefined ? defaultValue : undefined}
            onChange={(event) => onValueChange(event.target.value)}
        >
            {children}
        </select>
    );
    const Passthrough = ({ children }: any) => <>{children}</>;
    const SelectItem = ({ value, children }: any) => <option value={value}>{children}</option>;
    const SelectValue = () => null;
    return {
        Select,
        SelectTrigger: Passthrough,
        SelectContent: Passthrough,
        SelectItem,
        SelectValue,
    };
});

const user = {
    id: "u-1",
    email: "ana@example.com",
    firstName: "Ana",
    lastName: "Lopez",
    role: "user",
    isActive: true,
    createdAt: "2026-01-01T00:00:00Z",
};

const company = {
    id: "c-1",
    name: "Escuela Norte",
    role: "worker",
    isActiveMember: true,
    worklogDefinitions: {},
    ratesConfig: {},
    taxConfig: {},
};

const confirmationError = {
    response: {
        status: 409,
        data: {
            detail: "Superas los 10 monitores de tu plan",
            plan_limit: {
                code: "plan_limit_confirmation_required",
                plan: "pista_verde",
                role: "manager",
                included: 1,
                projected_count: 2,
                extra_members: 1,
                unit_price: 9,
                extra_cost: 9,
                monthly_total: 138,
                projected_peak_monitors: 0,
                projected_peak_managers: 2,
                pending_invitations: 0,
                upgrade_suggestion: null,
            },
        },
    },
};

function renderPage() {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    return render(
        <QueryClientProvider client={queryClient}>
            <UserDetailPage />
        </QueryClientProvider>
    );
}

/** Abre la pestana de empresas, cambia el rol a gestor y guarda la configuracion. */
async function changeRoleToManagerAndSave() {
    // Pestanas propias de ui/tabs (button con onClick, sin role="tab").
    fireEvent.click(await screen.findByRole("button", { name: "Empresas & Configuración" }));

    const roleSelect = (await screen.findAllByRole("combobox")).find((element) =>
        element.querySelector('option[value="manager"]')
    );
    expect(roleSelect).toBeDefined();
    fireEvent.change(roleSelect as HTMLElement, { target: { value: "manager" } });

    fireEvent.click(screen.getByRole("button", { name: /Actualizar Configuración en Escuela Norte/ }));
}

describe("UserDetailPage: cambio de rol con aviso de plan", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockGetUser.mockResolvedValue(user);
        mockGetUserCompanies.mockResolvedValue([company]);
        mockUpdateMemberRole.mockResolvedValue({ userId: "u-1", role: "manager" });
        mockUpdateMemberRates.mockResolvedValue({});
        mockUpdateMemberStatus.mockResolvedValue({});
    });

    // #288 (E): 409 de confirmacion al cambiar el rol en la ficha de usuario abre PlanLimitWarning.
    it("un 409 de confirmacion al cambiar el rol abre PlanLimitWarning", async () => {
        mockUpdateMemberRole.mockRejectedValueOnce(confirmationError);
        renderPage();

        await changeRoleToManagerAndSave();

        expect(await screen.findByText("Superas el plan Pista Verde")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Confirmar y continuar" })).toBeInTheDocument();
        expect(mockUpdateMemberRole).toHaveBeenCalledTimes(1);
        expect(mockUpdateMemberRole).toHaveBeenLastCalledWith("c-1", "u-1", "manager");
    });

    // #288 (E): al confirmar se reenvia updateMemberRole con confirmOverLimit true.
    it("al confirmar reenvia updateMemberRole con confirmOverLimit true", async () => {
        mockUpdateMemberRole.mockRejectedValueOnce(confirmationError);
        renderPage();

        await changeRoleToManagerAndSave();
        fireEvent.click(await screen.findByRole("button", { name: "Confirmar y continuar" }));

        await waitFor(() => {
            expect(mockUpdateMemberRole).toHaveBeenCalledTimes(2);
        });
        expect(mockUpdateMemberRole).toHaveBeenLastCalledWith("c-1", "u-1", "manager", { confirmOverLimit: true });
    });

    // #288 (E): cancelar el aviso no reenvia el cambio de rol.
    it("al cancelar el aviso no reenvia el cambio de rol", async () => {
        mockUpdateMemberRole.mockRejectedValueOnce(confirmationError);
        renderPage();

        await changeRoleToManagerAndSave();
        fireEvent.click(await screen.findByRole("button", { name: "Cancelar" }));

        await waitFor(() => {
            expect(screen.queryByText("Superas el plan Pista Verde")).not.toBeInTheDocument();
        });
        expect(mockUpdateMemberRole).toHaveBeenCalledTimes(1);
    });
});
