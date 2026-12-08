import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import CompanyDetailsPage from "@/app/(app)/admin/companies/[companyId]/page";

const { mockGetCompaniesDetailed, mockUpdateMemberRole, mockToast } = vi.hoisted(() => ({
    mockGetCompaniesDetailed: vi.fn(),
    mockUpdateMemberRole: vi.fn(),
    mockToast: vi.fn(),
}));

vi.mock("next/navigation", () => ({
    useParams: () => ({ companyId: "c-1" }),
    useRouter: () => ({ push: vi.fn(), back: vi.fn() }),
}));

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({ user: { id: "pa-1", role: "admin" } }),
}));

vi.mock("@/hooks/use-permissions", () => ({
    usePermissions: () => ({
        canManageMembers: true,
        canInviteMembers: false,
        canEditCompany: false,
        isReadOnlyView: false,
    }),
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: mockToast }),
}));

vi.mock("@/lib/api/companies", () => ({
    getCompaniesDetailed: (...args: any[]) => mockGetCompaniesDetailed(...args),
    updateMemberStatus: vi.fn(),
    updateMemberRole: (...args: any[]) => mockUpdateMemberRole(...args),
    getCompanyRates: vi.fn(),
    updateCompany: vi.fn(),
}));

// Componentes pesados de otras pestanas: no intervienen en el cambio de rol.
vi.mock("@/components/admin/add-member-dialog", () => ({ AddMemberDialog: () => null }));
vi.mock("@/components/admin/company-configuration-tab", () => ({ CompanyConfigurationTab: () => null }));
vi.mock("@/components/company/company-invitations-section", () => ({ CompanyInvitationsSection: () => null }));
vi.mock("@/components/admin/user-rates-edit-dialog", () => ({ UserRatesEditDialog: () => null }));

const company = {
    id: "c-1",
    name: "Escuela Norte",
    members: [
        {
            userId: "u-1",
            role: "worker",
            isActive: true,
            user: { id: "u-1", firstName: "Ana", lastName: "Lopez", email: "ana@example.com" },
        },
    ],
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
            <CompanyDetailsPage />
        </QueryClientProvider>
    );
}

describe("CompanyDetailsPage: cambio de rol con aviso de plan", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockGetCompaniesDetailed.mockResolvedValue([company]);
        mockUpdateMemberRole.mockResolvedValue({ userId: "u-1", role: "manager" });
    });

    // #288 (E): 409 plan_limit_confirmation_required al promover abre PlanLimitWarning.
    it("al promover a manager, un 409 de confirmacion abre PlanLimitWarning", async () => {
        mockUpdateMemberRole.mockRejectedValueOnce(confirmationError);
        renderPage();

        fireEvent.click(await screen.findByRole("button", { name: "Promover" }));

        expect(await screen.findByText("Superas el plan Pista Verde")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Confirmar y continuar" })).toBeInTheDocument();
        expect(mockUpdateMemberRole).toHaveBeenCalledTimes(1);
        expect(mockUpdateMemberRole).toHaveBeenLastCalledWith("c-1", "u-1", "manager");
    });

    // #288 (E): al confirmar se reenvia el cambio de rol con confirmOverLimit true.
    it("al confirmar reenvia updateMemberRole con confirmOverLimit true", async () => {
        mockUpdateMemberRole.mockRejectedValueOnce(confirmationError);
        renderPage();

        fireEvent.click(await screen.findByRole("button", { name: "Promover" }));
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

        fireEvent.click(await screen.findByRole("button", { name: "Promover" }));
        fireEvent.click(await screen.findByRole("button", { name: "Cancelar" }));

        await waitFor(() => {
            expect(screen.queryByText("Superas el plan Pista Verde")).not.toBeInTheDocument();
        });
        expect(mockUpdateMemberRole).toHaveBeenCalledTimes(1);
    });

    // #288 (E): un cambio de rol sin 409 de plan no abre el aviso.
    it("un cambio de rol correcto no abre PlanLimitWarning", async () => {
        renderPage();

        fireEvent.click(await screen.findByRole("button", { name: "Promover" }));

        await waitFor(() => {
            expect(mockUpdateMemberRole).toHaveBeenCalledTimes(1);
        });
        expect(screen.queryByRole("button", { name: "Confirmar y continuar" })).not.toBeInTheDocument();
    });
});
