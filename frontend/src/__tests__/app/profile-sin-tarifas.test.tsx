import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import ProfilePage from "@/app/(app)/profile/page";

// Issue #493 contrato 2: /profile deja de mostrar tarifas y tipos de turno.

const state = vi.hoisted(() => ({
    user: null as Record<string, unknown> | null,
    companies: [] as Array<Record<string, unknown>>,
}));

const settingsMocks = vi.hoisted(() => ({
    getUserRates: vi.fn(async () => []),
}));

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({ user: state.user, checkAuth: vi.fn() }),
}));

vi.mock("next/navigation", () => ({
    useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: vi.fn() }),
}));

vi.mock("@/components/auth/two-factor-card", () => ({
    TwoFactorCard: () => null,
}));

vi.mock("@/components/calendar-feed/calendar-feed-settings", () => ({
    CalendarFeedSettings: () => <div>Calendar feed settings</div>,
}));

vi.mock("@/lib/api/settings", () => ({
    getUserRates: settingsMocks.getUserRates,
    updateUserRates: vi.fn(),
    getCompanies: vi.fn(async () => []),
}));

vi.mock("@/lib/api/companies", () => ({
    getCompany: vi.fn(async () => state.companies[0]),
    getWorklogDefinitionsUsage: vi.fn(async () => ({})),
    updateWorklogDefinitions: vi.fn(),
}));

vi.mock("@/lib/api/users", () => ({
    updateMe: vi.fn(),
    changePassword: vi.fn(),
    requestPasswordSetupEmail: vi.fn(),
}));

// jsdom no implementa ResizeObserver, que usan los componentes Radix (Switch).
class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const RATES_CARD_TITLE = "Tarifas de la empresa";
const WORKLOG_CARD_TITLE = "Tipos de turno y pluses";
const SAVE_BUTTON = "Guardar tarifas";
const COMPANY_NAME = "Escuela Norte";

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

describe("ProfilePage: sin tarifas ni tipos de turno (#493)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        state.companies = [];
    });

    // Issue #493 contrato 2: el perfil deja de mostrar la tarjeta de tarifas ni la de tipos de turno.
    it("no muestra la tarjeta Tarifas de la empresa ni la de tipos de turno", async () => {
        state.companies = [
            {
                id: "company-1",
                name: COMPANY_NAME,
                worklogDefinitions: {},
                isManaged: false,
                hasSingleActiveMember: true,
                role: "worker",
            },
        ];
        setUser();

        renderWith(<ProfilePage />);

        expect(await screen.findByRole("heading", { level: 2, name: `En ${COMPANY_NAME}` })).toBeInTheDocument();
        expect(screen.queryByText(RATES_CARD_TITLE)).not.toBeInTheDocument();
        expect(screen.queryByText(WORKLOG_CARD_TITLE)).not.toBeInTheDocument();
        expect(screen.queryByText(SAVE_BUTTON)).not.toBeInTheDocument();
    });

    // Issue #493 contrato 2: el perfil no pide tarifas al backend.
    it("no llama a getUserRates", async () => {
        state.companies = [{ id: "company-1", name: COMPANY_NAME, worklogDefinitions: {}, isManaged: false, role: "worker" }];
        setUser();

        renderWith(<ProfilePage />);

        expect(await screen.findByRole("heading", { level: 2, name: "Mi cuenta" })).toBeInTheDocument();
        expect(settingsMocks.getUserRates).not.toHaveBeenCalled();
    });

    // Issue #493 contrato 2: el perfil conserva Mi cuenta y el bloque de empresa con preferencias y calendario.
    it("conserva Mi cuenta, Preferencias de avisos y el calendario de la empresa", async () => {
        state.companies = [{ id: "company-1", name: COMPANY_NAME, worklogDefinitions: {}, isManaged: false, role: "worker" }];
        setUser();

        renderWith(<ProfilePage />);

        const companyHeading = await screen.findByRole("heading", { level: 2, name: `En ${COMPANY_NAME}` });
        expect(screen.getByRole("heading", { level: 2, name: "Mi cuenta" })).toBeInTheDocument();
        expect(within(companyHeading.parentElement!).getByText("Solo esta empresa")).toBeInTheDocument();
        expect(await screen.findByText("Preferencias de avisos")).toBeInTheDocument();
        expect(screen.getByText("Calendar feed settings")).toBeInTheDocument();
    });
});
