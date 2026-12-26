import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import MyRatesPage from "@/app/(app)/my-rates/page";

// Issue #564: boton "Recalcular turnos con pluses pendientes" en Mis tarifas.
// Visible si el usuario puede editar sus tarifas: worker solo en empresa autonoma, manager/PA siempre.

const state = vi.hoisted(() => ({
    user: null as Record<string, unknown> | null,
    company: undefined as Record<string, unknown> | undefined,
}));

const toastMock = vi.hoisted(() => ({
    toast: vi.fn(),
}));

const settingsMocks = vi.hoisted(() => ({
    getUserRates: vi.fn(),
    updateUserRates: vi.fn(),
}));

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({ user: state.user, checkAuth: vi.fn() }),
}));

vi.mock("next/navigation", () => ({
    useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: toastMock.toast }),
}));

vi.mock("@/components/auth/two-factor-card", () => ({
    TwoFactorCard: () => null,
}));

vi.mock("@/components/calendar-feed/calendar-feed-settings", () => ({
    CalendarFeedSettings: () => <div>Calendar feed settings</div>,
}));

vi.mock("@/lib/api/settings", () => ({
    getUserRates: settingsMocks.getUserRates,
    updateUserRates: settingsMocks.updateUserRates,
    getCompanies: vi.fn(async () => []),
}));

vi.mock("@/lib/api/companies", () => ({
    getCompany: vi.fn(async () => state.company),
    getWorklogDefinitionsUsage: vi.fn(async () => ({})),
    updateWorklogDefinitions: vi.fn(),
}));

vi.mock("@/lib/api/users", () => ({
    updateMe: vi.fn(),
    changePassword: vi.fn(),
    requestPasswordSetupEmail: vi.fn(),
}));

// El diálogo real se monta en la página; su módulo de API se simula para no tocar la red.
vi.mock("@/lib/api/v2/missing-extras", () => ({
    previewMissingExtras: vi.fn(),
    applyMissingExtras: vi.fn(),
}));

// jsdom no implementa ResizeObserver, que usan los componentes Radix (Switch).
class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const COMPANY_NAME = "Escuela Norte";
const RATES_LABEL = "Tarifa para Tarde (€)";
const TRIGGER = "Recalcular turnos con pluses pendientes";
const MANAGED_NOTICE = /administración de esta empresa gestiona/;

function renderWith(ui: React.ReactElement) {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
    });
    return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
}

function setUser(overrides: Record<string, unknown> = {}) {
    state.user = {
        id: "user-1",
        email: "ana@test.com",
        firstName: "Ana",
        lastName: "Monitora",
        role: "user",
        isActive: true,
        activeCompanyId: "company-1",
        activeRole: "worker",
        ...overrides,
    };
}

function setCompany(overrides: Record<string, unknown> = {}) {
    state.company = {
        id: "company-1",
        name: COMPANY_NAME,
        isManaged: false,
        role: "worker",
        worklogDefinitions: {
            tarde: {
                label: "Tarde",
                unit: "hours",
                options: [{ name: "Nocturnidad", per_unit: false }],
            },
        },
        ...overrides,
    };
}

function setMember(ratesConfig: Record<string, unknown>) {
    settingsMocks.getUserRates.mockResolvedValue([
        {
            userId: "user-1",
            companyId: "company-1",
            isGross: false,
            ratesConfig,
            settings: {},
        },
    ]);
}

describe("MyRatesPage: recalculo de turnos con pluses pendientes (#564)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        settingsMocks.updateUserRates.mockResolvedValue({});
        setMember({ tarde: { base_rate: 12 } });
    });

    // Issue #564: worker en empresa autonoma puede editar sus tarifas -> boton visible
    it("muestra el boton de recalculo a un worker de empresa autonoma", async () => {
        setCompany({ isManaged: false, role: "worker" });
        setUser({ activeRole: "worker" });

        renderWith(<MyRatesPage />);

        // Espera a que la página cargue sus tarifas antes de comprobar el boton
        expect(await screen.findByLabelText(RATES_LABEL)).toBeInTheDocument();
        expect(await screen.findByRole("button", { name: TRIGGER })).toBeInTheDocument();
    });

    // Issue #564 (R-TAR-17 / access_policy.can_edit_member_rates): worker en empresa gestionada no edita -> sin boton
    it("no muestra el boton de recalculo a un worker de empresa gestionada", async () => {
        setCompany({ isManaged: true, role: "worker" });
        setUser({ activeRole: "worker" });

        renderWith(<MyRatesPage />);

        // El aviso de solo consulta aparece cuando la página ya ha cargado la empresa
        expect(await screen.findByText(MANAGED_NOTICE)).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: TRIGGER })).not.toBeInTheDocument();
    });

    // Issue #564 (access_policy.can_edit_member_rates): manager edita siempre -> boton visible
    it("muestra el boton de recalculo a un manager aunque la empresa sea gestionada", async () => {
        setCompany({ isManaged: true, role: "manager" });
        setUser({ activeRole: "manager" });

        renderWith(<MyRatesPage />);

        expect(await screen.findByLabelText(RATES_LABEL)).toBeInTheDocument();
        expect(await screen.findByRole("button", { name: TRIGGER })).toBeInTheDocument();
    });
});
