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

describe("Guardar tarifas solo con cambios (#357)", () => {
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

    describe("MyRatesPage", () => {
        // #515: los inputs se pintan antes de que el efecto haga reset con las tarifas;
        // no leer ni editar el formulario hasta ver el valor cargado.
        async function waitForLoadedValue(label: string | RegExp, value: string) {
            await waitFor(() => {
                expect((screen.getByLabelText(label) as HTMLInputElement).value).toBe(value);
            });
            return screen.getByLabelText(label) as HTMLInputElement;
        }

        function setupProfileMocks() {
            mocks.getCompany.mockResolvedValue({
                id: mocks.companyId,
                name: "Escuela Norte",
                isManaged: false,
                worklogDefinitions: { particular: { label: "Particular", unit: "hours" } },
                taxConfig: { IRPF: 0.15, SS: 0.0648 },
            });
            mocks.getUserRates.mockResolvedValue([
                {
                    id: crypto.randomUUID(),
                    userId: mocks.userId,
                    companyId: mocks.companyId,
                    role: "worker",
                    isActiveMember: true,
                    isGross: true,
                    ratesConfig: {
                        particular: {
                            base_rate: 30,
                            tax_overrides: { IRPF: 0.1 },
                        },
                    },
                },
            ]);
        }

        function setupExtrasMocks(isManaged: boolean) {
            mocks.getCompany.mockResolvedValue({
                id: mocks.companyId,
                name: "Escuela Norte",
                isManaged,
                worklogDefinitions: {
                    particular: { label: "Particular", unit: "hours", options: [{ name: "festivo", per_unit: true }] },
                    tutorial: { label: "Tutorial", unit: "hours" },
                },
                taxConfig: {},
            });
            mocks.getUserRates.mockResolvedValue([
                {
                    id: crypto.randomUUID(),
                    userId: mocks.userId,
                    companyId: mocks.companyId,
                    role: "worker",
                    isActiveMember: true,
                    isGross: false,
                    ratesConfig: {
                        particular: {
                            base_rate: 30,
                            tax_overrides: {},
                            // R-TAR-17: datos antiguos con per_unit dentro de extras; el formulario no lo usa
                            extras: { festivo: { value: 5, per_unit: true } },
                        },
                        tutorial: { base_rate: 10, tax_overrides: {} },
                    },
                },
            ]);
        }

        // R-TAR-17, R-ACC-70: empresa gestionada, el worker ve el importe y el modo en solo lectura
        it("muestra los pluses en solo lectura al worker de empresa gestionada (R-ACC-70)", async () => {
            setupExtrasMocks(true);
            renderWithQuery(<MyRatesPage />);

            const input = await waitForLoadedValue("festivo (€)", "5");
            expect(input).toBeDisabled();
            // R-TAR-17: el modo de calculo es texto, no un switch
            expect(screen.getByText("Por hora")).toBeInTheDocument();
            expect(screen.queryByRole("switch", { name: "festivo por unidad" })).not.toBeInTheDocument();
            expect(screen.queryByText("Pluses de Tutorial")).not.toBeInTheDocument();
        });

        // R-TAR-17, R-ACC-71: en empresa autonoma edita el importe; se guarda { value } sin per_unit
        it("guarda el importe del plus editado en ratesConfig sin per_unit (R-TAR-17, R-ACC-71)", async () => {
            setupExtrasMocks(false);
            renderWithQuery(<MyRatesPage />);

            const input = await waitForLoadedValue("festivo (€)", "5");
            fireEvent.change(input, { target: { value: "9" } });
            const saveButton = screen.getByRole("button", { name: "Guardar tarifas" });
            await waitFor(() => expect(saveButton).toBeEnabled());
            fireEvent.click(saveButton);

            await waitFor(() => expect(mocks.updateUserRates).toHaveBeenCalledTimes(1));
            const ratesConfig = mocks.updateUserRates.mock.calls[0][2].ratesConfig;
            expect(ratesConfig.particular.extras).toEqual({ festivo: { value: 9 } });
        });

        // R-TAR-17, R-TAR-19: al guardar sin tocar pluses se conservan sus importes, sin per_unit heredado
        it("conserva los importes de los extras al guardar sin tocar los pluses", async () => {
            setupExtrasMocks(false);
            renderWithQuery(<MyRatesPage />);

            const rateInput = await waitForLoadedValue(/Tarifa para Particular/i, "30");
            fireEvent.change(rateInput, { target: { value: "31" } });
            const saveButton = screen.getByRole("button", { name: "Guardar tarifas" });
            await waitFor(() => expect(saveButton).toBeEnabled());
            fireEvent.click(saveButton);

            await waitFor(() => expect(mocks.updateUserRates).toHaveBeenCalledTimes(1));
            const ratesConfig = mocks.updateUserRates.mock.calls[0][2].ratesConfig;
            expect(ratesConfig.particular.base_rate).toBe(31);
            expect(ratesConfig.particular.extras).toEqual({ festivo: { value: 5 } });
        });

        it("deshabilita Guardar Tarifas al cargar y se habilita/deshabilita al editar o revertir tarifa", async () => {
            setupProfileMocks();
            renderWithQuery(<MyRatesPage />);

            const rateInput = await waitForLoadedValue(/Tarifa para Particular/i, "30");
            const saveButton = screen.getByRole("button", { name: "Guardar tarifas" });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });

            fireEvent.change(rateInput, { target: { value: "40" } });
            await waitFor(() => {
                expect(saveButton).toBeEnabled();
            });

            fireEvent.change(rateInput, { target: { value: "30" } });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });
        });

        it("habilita al editar un override vacio de empresa y deshabilita al vaciarlo", async () => {
            setupProfileMocks();
            renderWithQuery(<MyRatesPage />);

            await waitForLoadedValue(/Tarifa para Particular/i, "30");
            const saveButton = screen.getByRole("button", { name: "Guardar tarifas" });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });

            const ssInput = screen.getByLabelText(/SS \(%\)/i);
            fireEvent.change(ssInput, { target: { value: "5" } });
            await waitFor(() => {
                expect(saveButton).toBeEnabled();
            });

            fireEvent.change(ssInput, { target: { value: "" } });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });
        });

        it("vuelve a deshabilitar Guardar Tarifas tras guardar con exito", async () => {
            setupProfileMocks();
            renderWithQuery(<MyRatesPage />);

            const rateInput = await waitForLoadedValue(/Tarifa para Particular/i, "30");
            const saveButton = screen.getByRole("button", { name: "Guardar tarifas" });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });

            fireEvent.change(rateInput, { target: { value: "40" } });
            await waitFor(() => {
                expect(saveButton).toBeEnabled();
            });

            fireEvent.click(saveButton);

            await waitFor(() => {
                expect(mocks.updateUserRates).toHaveBeenCalledTimes(1);
            });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });
        });

        it("mantiene Guardar Tarifas habilitado si guardar falla", async () => {
            setupProfileMocks();
            mocks.updateUserRates.mockRejectedValueOnce(new Error("Network error"));
            renderWithQuery(<MyRatesPage />);

            const rateInput = await waitForLoadedValue(/Tarifa para Particular/i, "30");
            const saveButton = screen.getByRole("button", { name: "Guardar tarifas" });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });

            fireEvent.change(rateInput, { target: { value: "40" } });
            await waitFor(() => {
                expect(saveButton).toBeEnabled();
            });

            fireEvent.click(saveButton);

            await waitFor(() => {
                expect(mocks.updateUserRates).toHaveBeenCalledTimes(1);
            });
            await waitFor(() => {
                expect(saveButton).toBeEnabled();
            });
        });
    });

    describe("UserRatesEditDialog", () => {
        function renderDialog() {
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
                isGross: true,
                ratesConfig: { particular: { base_rate: 25 } },
            };

            return renderWithQuery(
                <UserRatesEditDialog
                    userId={mocks.userId}
                    company={company as any}
                    member={member as any}
                    userName="Ana Lopez"
                    open={true}
                    onOpenChange={vi.fn()}
                />
            );
        }

        it("deshabilita Guardar Cambios al abrir y responde a editar, revertir y guardar", async () => {
            renderDialog();

            const saveButton = await screen.findByRole("button", { name: "Guardar Cambios" });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });

            const rateInput = screen.getByDisplayValue("25");
            fireEvent.change(rateInput, { target: { value: "35" } });
            await waitFor(() => {
                expect(saveButton).toBeEnabled();
            });

            fireEvent.change(rateInput, { target: { value: "25" } });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });

            const irpfInput = screen.getByLabelText(/IRPF \(%\)/i);
            fireEvent.change(irpfInput, { target: { value: "10" } });
            await waitFor(() => {
                expect(saveButton).toBeEnabled();
            });

            fireEvent.change(irpfInput, { target: { value: "" } });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });

            fireEvent.change(rateInput, { target: { value: "35" } });
            await waitFor(() => {
                expect(saveButton).toBeEnabled();
            });

            fireEvent.click(saveButton);

            await waitFor(() => {
                expect(mocks.updateMemberRates).toHaveBeenCalledTimes(1);
            });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });
        });
    });

    describe("AdminUserDetailPage", () => {
        function setupAdminMocks() {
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
        }

        it("deshabilita Actualizar Configuracion al abrir y responde a editar, revertir, modo y guardar", async () => {
            setupAdminMocks();
            renderWithQuery(<AdminUserDetailPage />);

            fireEvent.click(await screen.findByRole("button", { name: "Empresas & Configuración" }));

            const saveButton = await screen.findByRole("button", { name: /Actualizar Configuración en Escuela Norte/ });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });

            const rateInput = screen.getByDisplayValue("25");
            fireEvent.change(rateInput, { target: { value: "40" } });
            await waitFor(() => {
                expect(saveButton).toBeEnabled();
            });

            fireEvent.change(rateInput, { target: { value: "25" } });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });

            fireEvent.click(screen.getByRole("button", { name: "Cambiar a tarifa neta" }));
            await waitFor(() => {
                expect(saveButton).toBeEnabled();
            });

            fireEvent.click(screen.getByRole("button", { name: "Cambiar a tarifa bruta" }));
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });

            fireEvent.change(rateInput, { target: { value: "40" } });
            await waitFor(() => {
                expect(saveButton).toBeEnabled();
            });

            fireEvent.click(saveButton);

            await waitFor(() => {
                expect(mocks.updateMemberRates).toHaveBeenCalledTimes(1);
            });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });
        });
    });

    describe("ManagerUserDetailsPage", () => {
        async function setupManagerPage() {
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
                isGross: true,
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
        }

        it("deshabilita Actualizar Configuracion al abrir y responde a editar, revertir y guardar", async () => {
            await setupManagerPage();

            const saveButton = await screen.findByRole("button", { name: /Actualizar Configuración en Escuela Norte/ });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });

            const rateInput = screen.getByDisplayValue("25");
            fireEvent.change(rateInput, { target: { value: "40" } });
            await waitFor(() => {
                expect(saveButton).toBeEnabled();
            });

            fireEvent.change(rateInput, { target: { value: "25" } });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });

            fireEvent.change(rateInput, { target: { value: "40" } });
            await waitFor(() => {
                expect(saveButton).toBeEnabled();
            });

            fireEvent.click(saveButton);

            await waitFor(() => {
                expect(mocks.updateMemberRates).toHaveBeenCalledTimes(1);
            });
            await waitFor(() => {
                expect(saveButton).toBeDisabled();
            });
        });
    });
});
