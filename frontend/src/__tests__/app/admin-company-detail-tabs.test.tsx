import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Issue #597: la ficha de empresa conserva lo editado en "Configuración" e "Invitaciones" al cambiar de pestana.

const { getCompaniesDetailed, listInvitations, getCompanyManagerSettings, updateCompany } = vi.hoisted(() => ({
    getCompaniesDetailed: vi.fn(),
    listInvitations: vi.fn(),
    getCompanyManagerSettings: vi.fn(),
    updateCompany: vi.fn(),
}));

vi.mock("@/lib/api/companies", () => ({
    getCompaniesDetailed,
    updateCompany,
    updateCompanyManagerSettings: vi.fn(),
    getCompanyManagerSettings,
    updateMemberStatus: vi.fn(),
    updateMemberRole: vi.fn(),
    getCompanyRates: vi.fn().mockResolvedValue([]),
    getWorklogDefinitionsUsage: vi.fn().mockResolvedValue({}),
}));

vi.mock("@/lib/api/v2/invitations", () => ({
    listInvitations,
    createInvitation: vi.fn(),
    resendInvitation: vi.fn(),
    cancelInvitation: vi.fn(),
}));

vi.mock("@/lib/api/v2/modules", () => ({ getSubscriptions: vi.fn().mockResolvedValue([]) }));
vi.mock("@/hooks/use-permissions", () => ({
    usePermissions: () => ({
        isPlatformAdmin: true,
        role: "admin",
        canEditCompany: true,
        canManageMembers: true,
        canInviteMembers: true,
        isReadOnlyView: false,
    }),
}));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ user: { role: "admin" } }) }));
vi.mock("next/navigation", () => ({
    useParams: () => ({ companyId: "c-1" }),
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));
vi.mock("@/hooks/use-toast", () => ({ useToast: () => ({ toast: vi.fn() }) }));
vi.mock("@/components/push/notification-settings", () => ({ NotificationSettings: () => null }));
vi.mock("@/components/admin/add-member-dialog", () => ({ AddMemberDialog: () => null }));
vi.mock("@/components/admin/user-rates-edit-dialog", () => ({ UserRatesEditDialog: () => null }));
vi.mock("@/components/modules/CompanyModulesList", () => ({ CompanyModulesList: () => null }));
vi.mock("@/components/admin/worklog-definition-builder", () => ({
    WorklogDefinitionBuilder: () => <div data-testid="worklog-builder" />,
}));
vi.mock("@/components/admin/company-plan-months", () => ({ CompanyPlanMonths: () => <div /> }));
vi.mock("@/components/admin/tax-config-builder", () => ({ TaxConfigBuilder: () => <div /> }));

import CompanyDetailsPage from "@/app/(app)/admin/companies/[companyId]/page";

class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const SWITCH_LABEL = "Tarifa bruta por defecto para miembros nuevos";
const EMAIL_LABEL = "Correo del trabajador a invitar";

function renderPage() {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    return render(
        <QueryClientProvider client={client}>
            <CompanyDetailsPage />
        </QueryClientProvider>,
    );
}

describe("CompanyDetailsPage: pestanas con estado conservado (#597)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        getCompaniesDetailed.mockResolvedValue([
            {
                id: "c-1",
                name: "Escuela Sierra",
                isActive: true,
                isManaged: false,
                taxConfig: { social_security: 0, irpf_base: 0 },
                settings: { default_is_gross: false },
                platformSettings: { plan: "personalizado", limits: { max_monitors: 15, max_managers: 3 }, modules: {} },
                worklogDefinitions: {},
                members: [],
            },
        ]);
        listInvitations.mockResolvedValue([]);
        getCompanyManagerSettings.mockResolvedValue({ settings: { default_is_gross: false } });
        updateCompany.mockResolvedValue({});
    });

    // Issue #597, contrato 2: el interruptor editado en Configuración sigue activo tras ir a Trabajadores y volver
    it("conserva el interruptor de tarifa bruta al cambiar a Trabajadores y volver a Configuración", async () => {
        renderPage();

        fireEvent.click(await screen.findByRole("button", { name: "Configuración" }));
        expect(screen.getByLabelText(SWITCH_LABEL)).toHaveAttribute("aria-checked", "false");
        fireEvent.click(screen.getByLabelText(SWITCH_LABEL));
        expect(screen.getByLabelText(SWITCH_LABEL)).toHaveAttribute("aria-checked", "true");

        fireEvent.click(screen.getByRole("button", { name: "Trabajadores (0)" }));
        fireEvent.click(screen.getByRole("button", { name: "Configuración" }));

        expect(screen.getByLabelText(SWITCH_LABEL)).toHaveAttribute("aria-checked", "true");
    });

    // Issue #597, contrato 2: el email escrito en Invitaciones sigue tras cambiar de pestana
    it("conserva el email escrito en Invitaciones al cambiar de pestana", async () => {
        renderPage();

        fireEvent.click(await screen.findByRole("button", { name: "Invitaciones" }));
        fireEvent.change(await screen.findByLabelText(EMAIL_LABEL), { target: { value: "monitor@escuela.es" } });

        fireEvent.click(screen.getByRole("button", { name: "Trabajadores (0)" }));
        fireEvent.click(screen.getByRole("button", { name: "Invitaciones" }));

        expect(screen.getByLabelText(EMAIL_LABEL)).toHaveValue("monitor@escuela.es");
    });
});
