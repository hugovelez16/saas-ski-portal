import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import MyRatesPage from "@/app/(app)/my-rates/page";
import { UserRatesEditDialog } from "@/components/admin/user-rates-edit-dialog";
import AdminUserDetailPage from "@/app/(app)/admin/users/[userId]/page";
import ManagerUserDetailsPage from "@/app/(app)/manager/users/[userId]/page";

class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const mocks = vi.hoisted(() => ({
    userId: "",
    companyId: "",
    managerId: "",
    authUser: null as Record<string, unknown> | null,
    getCompany: vi.fn(),
    getUserRates: vi.fn(),
    updateUserRates: vi.fn(),
    getUser: vi.fn(),
    getUserCompanies: vi.fn(),
    getMyCompanies: vi.fn(),
    updateMemberRates: vi.fn(),
    updateMemberRole: vi.fn(),
    updateMemberStatus: vi.fn(),
    getWorkLogsPage: vi.fn(),
    getWorkLogs: vi.fn(),
    toast: vi.fn(),
    canToggleMemberStatus: vi.fn(() => false),
}));

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({ user: mocks.authUser, checkAuth: vi.fn() }),
}));

vi.mock("next/navigation", () => ({
    useParams: () => ({ userId: mocks.userId }),
    useRouter: () => ({ push: vi.fn(), back: vi.fn() }),
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: mocks.toast }),
}));

vi.mock("@/hooks/use-mobile-layout", () => ({
    useMobileLayout: () => false,
}));

vi.mock("@/hooks/use-permissions", () => ({
    usePermissions: (company: { isManaged?: boolean } | null = null) => {
        const role = (mocks.authUser?.activeRole as string | undefined) ?? "worker";
        return {
            role,
            canEditRates: () => role === "manager" || !company?.isManaged,
            canToggleMemberStatus: mocks.canToggleMemberStatus,
        };
    },
}));

vi.mock("@/components/auth/two-factor-card", () => ({ TwoFactorCard: () => null }));
vi.mock("@/components/calendar-feed/calendar-feed-settings", () => ({ CalendarFeedSettings: () => null }));
vi.mock("@/components/push/push-settings", () => ({ PushSettings: () => null }));
vi.mock("@/components/push/push-preferences", () => ({ PushPreferences: () => null }));
vi.mock("@/components/work-log/work-logs-table", () => ({ WorkLogsTable: () => null }));
vi.mock("@/components/admin/user-edit-dialog", () => ({ UserEditDialog: () => null }));
vi.mock("@/components/work-log/user-dialog", () => ({ UserCreateWorkLogDialog: () => null }));
vi.mock("@/components/work-log/details-dialog", () => ({ WorkLogDetailsDialog: () => null }));
vi.mock("@/components/dashboard/overview-v2", () => ({ OverviewV3: () => null }));
vi.mock("@/components/dashboard/analytics-v2", () => ({ AnalyticsV2: () => null }));
vi.mock("@/components/ui/filter-bar", () => ({ FilterBar: () => null }));

vi.mock("@/lib/api/settings", () => ({
    getUserRates: (...args: any[]) => mocks.getUserRates(...args),
    updateUserRates: (...args: any[]) => mocks.updateUserRates(...args),
    getCompanies: vi.fn(async () => []),
}));

vi.mock("@/lib/api/companies", () => ({
    getCompany: (...args: any[]) => mocks.getCompany(...args),
    getMyCompanies: (...args: any[]) => mocks.getMyCompanies(...args),
    updateMemberRates: (...args: any[]) => mocks.updateMemberRates(...args),
    updateMemberRole: (...args: any[]) => mocks.updateMemberRole(...args),
    updateMemberStatus: (...args: any[]) => mocks.updateMemberStatus(...args),
}));

vi.mock("@/lib/api/users", () => ({
    getUser: (...args: any[]) => mocks.getUser(...args),
    getUserCompanies: (...args: any[]) => mocks.getUserCompanies(...args),
    updateMe: vi.fn(),
    changePassword: vi.fn(),
}));

vi.mock("@/lib/api/v2/work-log-queries", () => ({
    getWorkLogsPage: (...args: any[]) => mocks.getWorkLogsPage(...args),
    getWorkLogs: (...args: any[]) => mocks.getWorkLogs(...args),
}));

vi.mock("@/lib/api/v2/work-logs", () => ({
    deleteWorkLog: vi.fn(),
}));

function renderWithQuery(ui: React.ReactElement) {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    return render(
        <QueryClientProvider client={queryClient}>
            {ui}
        </QueryClientProvider>
    );
}

describe("Control de tarifa neta/bruta sin interruptor en las 4 vistas (#355)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mocks.userId = crypto.randomUUID();
        mocks.companyId = crypto.randomUUID();
        mocks.managerId = crypto.randomUUID();
        mocks.authUser = {
            id: mocks.userId,
            email: "monitor@example.com",
            firstName: "Ana",
            lastName: "Lopez",
            role: "user",
            isActive: true,
            activeCompanyId: mocks.companyId,
            activeRole: "worker",
        };
        mocks.updateUserRates.mockResolvedValue({});
        mocks.updateMemberRates.mockResolvedValue({});
        mocks.updateMemberRole.mockResolvedValue({});
        mocks.updateMemberStatus.mockResolvedValue({});
        mocks.getWorkLogsPage.mockResolvedValue({ items: [], total: 0 });
        mocks.getWorkLogs.mockResolvedValue([]);
    });

    it("MyRatesPage: permite cambiar de neta a bruta sin interruptor y envia isGross true al guardar", async () => {
        mocks.getCompany.mockResolvedValue({
            id: mocks.companyId,
            name: "Escuela Norte",
            isManaged: false,
            worklogDefinitions: { particular: { label: "Particular", unit: "hours" } },
            taxConfig: { IRPF: 0.15 },
        });
        mocks.getUserRates.mockResolvedValue([
            {
                id: crypto.randomUUID(),
                userId: mocks.userId,
                companyId: mocks.companyId,
                role: "worker",
                isActiveMember: true,
                isGross: false,
                ratesConfig: { particular: { base_rate: 30 } },
            },
        ]);

        renderWithQuery(<MyRatesPage />);

        expect(await screen.findByText("Tarifa neta (sin deducción)")).toBeInTheDocument();
        expect(screen.queryByRole("switch")).not.toBeInTheDocument();

        // El texto de tarifa neta aparece con los valores por defecto, antes de que lleguen la
        // empresa y las tarifas. Hasta entonces el boton esta deshabilitado y el formulario se
        // reinicia al llegar los datos, asi que se espera a que el formulario este cargado.
        expect(await screen.findByDisplayValue("30")).toBeInTheDocument();
        const switchBtn = screen.getByRole("button", { name: "Cambiar a tarifa bruta" });
        await waitFor(() => expect(switchBtn).toBeEnabled());
        fireEvent.click(switchBtn);

        expect(await screen.findByText("Tarifa bruta (se descuentan los impuestos)")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Cambiar a tarifa neta" })).toBeInTheDocument();
        expect(screen.getByLabelText(/IRPF/)).toBeInTheDocument();
        expect(mocks.updateUserRates).not.toHaveBeenCalled();

        fireEvent.click(screen.getByRole("button", { name: "Guardar tarifas" }));

        await waitFor(() => {
            expect(mocks.updateUserRates).toHaveBeenCalledWith(
                mocks.companyId,
                mocks.userId,
                expect.objectContaining({ isGross: true })
            );
        });
    });

    it("MyRatesPage: en empresa gestionada muestra el estado actual y el boton deshabilitado", async () => {
        mocks.getCompany.mockResolvedValue({
            id: mocks.companyId,
            name: "Escuela Norte",
            isManaged: true,
            worklogDefinitions: { particular: { label: "Particular", unit: "hours" } },
            taxConfig: { IRPF: 0.15 },
        });
        mocks.getUserRates.mockResolvedValue([
            {
                id: crypto.randomUUID(),
                userId: mocks.userId,
                companyId: mocks.companyId,
                role: "worker",
                isActiveMember: true,
                isGross: false,
                ratesConfig: { particular: { base_rate: 30 } },
            },
        ]);

        renderWithQuery(<MyRatesPage />);

        expect(await screen.findByText("Tarifa neta (sin deducción)")).toBeInTheDocument();
        const switchBtn = screen.getByRole("button", { name: "Cambiar a tarifa bruta" });
        expect(switchBtn).toBeDisabled();

        fireEvent.click(switchBtn);
        expect(screen.getByText("Tarifa neta (sin deducción)")).toBeInTheDocument();
    });

    it("UserRatesEditDialog: cambia de neta a bruta sin interruptor y envia isGross true al guardar", async () => {
        const company = {
            id: mocks.companyId,
            name: "Escuela Norte",
            isManaged: false,
            worklogDefinitions: { particular: { label: "Particular", unit: "hours" } },
            taxConfig: { IRPF: 0.15 },
            isActive: true,
            createdAt: "2026-01-01T00:00:00Z",
        };
        const member = {
            id: crypto.randomUUID(),
            userId: mocks.userId,
            companyId: mocks.companyId,
            role: "worker" as const,
            isActiveMember: true,
            isGross: false,
            ratesConfig: { particular: { base_rate: 25 } },
        };

        renderWithQuery(
            <UserRatesEditDialog
                userId={mocks.userId}
                company={company as any}
                member={member as any}
                userName="Ana Lopez"
                open={true}
                onOpenChange={vi.fn()}
            />
        );

        expect(await screen.findByText("Tarifa neta (sin deducción)")).toBeInTheDocument();
        expect(screen.queryByRole("switch")).not.toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: "Cambiar a tarifa bruta" }));

        expect(screen.getByText("Tarifa bruta (se descuentan los impuestos)")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Cambiar a tarifa neta" })).toBeInTheDocument();
        expect(screen.getByLabelText(/IRPF/)).toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: "Guardar Cambios" }));

        await waitFor(() => {
            expect(mocks.updateMemberRates).toHaveBeenCalledWith(
                mocks.companyId,
                mocks.userId,
                expect.any(Object),
                true
            );
        });
    });

    it("AdminUserDetailPage: cambia de bruta a neta sin interruptor de tarifa y envia isGross false", async () => {
        mocks.getUser.mockResolvedValue({
            id: mocks.userId,
            email: "monitor@example.com",
            firstName: "Ana",
            lastName: "Lopez",
            role: "user",
            isActive: true,
            createdAt: "2026-01-01T00:00:00Z",
        });
        mocks.getUserCompanies.mockResolvedValue([
            {
                id: mocks.companyId,
                name: "Escuela Norte",
                role: "worker",
                isActiveMember: true,
                isGross: true,
                worklogDefinitions: { particular: { label: "Particular", unit: "hours" } },
                ratesConfig: { particular: { base_rate: 25 } },
                taxConfig: { IRPF: 0.15 },
                isManaged: false,
            },
        ]);

        renderWithQuery(<AdminUserDetailPage />);

        fireEvent.click(await screen.findByRole("button", { name: "Empresas & Configuración" }));

        expect(await screen.findByText("Tarifa bruta (se descuentan los impuestos)")).toBeInTheDocument();
        expect(screen.getByLabelText(/IRPF/)).toBeInTheDocument();
        // El unico switch en la tarjeta es el de Usuario Activo.
        expect(screen.getAllByRole("switch")).toHaveLength(1);

        fireEvent.click(screen.getByRole("button", { name: "Cambiar a tarifa neta" }));

        expect(screen.getByText("Tarifa neta (sin deducción)")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Cambiar a tarifa bruta" })).toBeInTheDocument();
        expect(screen.queryByLabelText(/IRPF/)).not.toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: /Actualizar Configuración en Escuela Norte/ }));

        await waitFor(() => {
            expect(mocks.updateMemberRates).toHaveBeenCalledWith(
                mocks.companyId,
                mocks.userId,
                expect.any(Object),
                false
            );
        });
    });

    it("ManagerUserDetailsPage: cambia de neta a bruta sin interruptor de tarifa y envia isGross true", async () => {
        mocks.authUser = {
            id: mocks.managerId,
            email: "manager@example.com",
            firstName: "Luis",
            lastName: "Gestor",
            role: "user",
            isActive: true,
            activeCompanyId: mocks.companyId,
            activeRole: "manager",
        };
        mocks.getUser.mockResolvedValue({
            id: mocks.userId,
            email: "monitor@example.com",
            firstName: "Ana",
            lastName: "Lopez",
            role: "user",
            isActive: true,
            createdAt: "2026-01-01T00:00:00Z",
        });
        const companyEntry = {
            id: mocks.companyId,
            name: "Escuela Norte",
            role: "worker",
            isActiveMember: true,
            isGross: false,
            worklogDefinitions: { particular: { label: "Particular", unit: "hours" } },
            ratesConfig: { particular: { base_rate: 25 } },
            taxConfig: { IRPF: 0.15 },
            isManaged: false,
        };
        mocks.getUserCompanies.mockResolvedValue([companyEntry]);
        mocks.getMyCompanies.mockResolvedValue([{ id: mocks.companyId, name: "Escuela Norte" }]);

        const paramsPromise = Promise.resolve({ userId: mocks.userId });

        await act(async () => {
            renderWithQuery(
                <React.Suspense fallback={null}>
                    <ManagerUserDetailsPage params={paramsPromise} />
                </React.Suspense>
            );
        });

        fireEvent.click(await screen.findByRole("button", { name: "Tarifas" }));

        expect(await screen.findByText("Tarifa neta (sin deducción)")).toBeInTheDocument();
        expect(screen.queryByRole("switch")).not.toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: "Cambiar a tarifa bruta" }));

        expect(screen.getByText("Tarifa bruta (se descuentan los impuestos)")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Cambiar a tarifa neta" })).toBeInTheDocument();
        expect(screen.getByLabelText(/IRPF/)).toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: /Actualizar Configuración en Escuela Norte/ }));

        await waitFor(() => {
            expect(mocks.updateMemberRates).toHaveBeenCalledWith(
                mocks.companyId,
                mocks.userId,
                expect.any(Object),
                true
            );
        });
    });
});
