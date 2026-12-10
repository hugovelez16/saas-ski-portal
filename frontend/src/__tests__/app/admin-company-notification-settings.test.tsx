import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { getCompaniesDetailed, getSubscriptions, getNotificationSettings, permissions } = vi.hoisted(() => ({
    getCompaniesDetailed: vi.fn(),
    getSubscriptions: vi.fn(),
    getNotificationSettings: vi.fn(),
    permissions: { isReadOnlyView: false },
}));

vi.mock("@/lib/api/companies", () => ({
    getCompaniesDetailed,
    updateCompany: vi.fn(),
    updateMemberStatus: vi.fn(),
    updateMemberRole: vi.fn(),
    getCompanyRates: vi.fn().mockResolvedValue([]),
}));

vi.mock("@/lib/api/v2/modules", () => ({ getSubscriptions }));
vi.mock("@/lib/api/v2/notification-settings", async (importOriginal) => {
    const actual = await importOriginal<typeof import("@/lib/api/v2/notification-settings")>();
    return { ...actual, getNotificationSettings, saveNotificationSettings: vi.fn() };
});
vi.mock("@/hooks/use-permissions", () => ({
    usePermissions: () => ({
        canEditCompany: true,
        canManageMembers: true,
        canInviteMembers: true,
        isReadOnlyView: permissions.isReadOnlyView,
    }),
}));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ user: { role: "admin" } }) }));
vi.mock("next/navigation", () => ({
    useParams: () => ({ companyId: "c-1" }),
    useRouter: () => ({ push: vi.fn() }),
}));
vi.mock("@/hooks/use-toast", () => ({ useToast: () => ({ toast: vi.fn() }) }));
vi.mock("@/components/admin/add-member-dialog", () => ({ AddMemberDialog: () => null }));
vi.mock("@/components/company/company-invitations-section", () => ({ CompanyInvitationsSection: () => null }));
vi.mock("@/components/admin/company-configuration-tab", () => ({ CompanyConfigurationTab: () => null }));
vi.mock("@/components/admin/user-rates-edit-dialog", () => ({ UserRatesEditDialog: () => null }));

import CompanyDetailsPage from "@/app/(app)/admin/companies/[companyId]/page";

class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const settings = {
    mode: "automatico" as const,
    email_fallback: false,
    updated_at: "2026-12-01T10:00:00Z",
    templates: {
        work_log_assigned: { title: "Nuevo turno", body: "Tienes un turno en {empresa}." },
        work_log_changed: { title: "Turno modificado", body: "Revisa el turno de {tipo}." },
        work_log_cancelled: { title: "Turno cancelado", body: "El turno se ha cancelado." },
    },
};

function renderPage() {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    return render(<QueryClientProvider client={client}><CompanyDetailsPage /></QueryClientProvider>);
}

async function openSettings() {
    fireEvent.click(await screen.findByRole("button", { name: "Configuración" }));
}

describe("CompanyDetailsPage: avisos de turno", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        permissions.isReadOnlyView = false;
        getCompaniesDetailed.mockResolvedValue([{
            id: "c-1", name: "Escuela Sierra", isActive: true, isManaged: false,
            taxConfig: {}, settings: {}, worklogDefinitions: {}, members: [],
        }]);
        getSubscriptions.mockResolvedValue([{
            status: "active", module: { codeName: "push_notifications", isActive: true },
        }]);
        getNotificationSettings.mockResolvedValue(settings);
    });

    it("PA ve el bloque en Configuración y carga sus ajustes", async () => {
        renderPage();
        await openSettings();

        expect(await screen.findByText("Notificaciones de turnos")).toBeInTheDocument();
        expect(getSubscriptions).toHaveBeenCalledWith({ companyId: "c-1" });
        expect(await screen.findByRole("radio", { name: "Automático" })).toBeInTheDocument();
        expect(getNotificationSettings).toHaveBeenCalledWith("c-1");
    });

    it("muestra el aviso si el modulo push no esta activo y no carga ajustes", async () => {
        getSubscriptions.mockResolvedValue([]);
        renderPage();
        await openSettings();

        expect(await screen.findByText(/Esta empresa no tiene activo el módulo de notificaciones push/)).toBeInTheDocument();
        expect(getNotificationSettings).not.toHaveBeenCalled();
    });

    it("no monta el bloque ni consulta el backend en vista de solo lectura", async () => {
        permissions.isReadOnlyView = true;
        renderPage();
        await openSettings();

        expect(screen.queryByText("Notificaciones de turnos")).not.toBeInTheDocument();
        expect(getSubscriptions).not.toHaveBeenCalled();
        expect(getNotificationSettings).not.toHaveBeenCalled();
    });
});
