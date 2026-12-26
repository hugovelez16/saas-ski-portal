import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import MyRatesPage from "@/app/(app)/my-rates/page";

// Issue #493: las tarifas y los tipos de turno se mueven de /profile a /my-rates.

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

const PAGE_TITLE = "Mis tarifas";
const RATES_CARD_TITLE = "Tarifas de la empresa";
const WORKLOG_CARD_TITLE = "Tipos de turno y pluses";
const EDITABLE_TEXT = "Gestiona tus tarifas para la empresa activa.";
const READ_ONLY_TEXT = "Consulta las tarifas fijadas por la dirección (Modo gestionado).";
const NO_COMPANY_TEXT = "Selecciona una empresa para ver tus tarifas.";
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

describe("MyRatesPage: pagina /my-rates", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        state.companies = [];
    });

    // Issue #493 contrato 1: titulo h1 de la pagina nueva.
    it("muestra el titulo h1 Mis tarifas", async () => {
        setUser();

        renderWith(<MyRatesPage />);

        expect(await screen.findByRole("heading", { level: 1, name: PAGE_TITLE })).toBeInTheDocument();
    });

    // Issue #493 contrato 1: sin empresa activa no hay tarifas que cargar.
    it("sin empresa activa muestra el aviso de seleccionar empresa y no la tarjeta de tarifas", async () => {
        setUser({ activeCompanyId: undefined });

        renderWith(<MyRatesPage />);

        expect(await screen.findByText(NO_COMPANY_TEXT)).toBeInTheDocument();
        expect(screen.queryByText(RATES_CARD_TITLE)).not.toBeInTheDocument();
        expect(settingsMocks.getUserRates).not.toHaveBeenCalled();
    });

    // Issue #493 contrato 1 (R-ACC-70 y R-ACC-71): worker autonomo edita sus tarifas.
    it("permite editar a un trabajador en empresa autonoma (isManaged false)", async () => {
        state.companies = [{ id: "company-1", name: COMPANY_NAME, worklogDefinitions: {}, isManaged: false, role: "worker" }];
        setUser();

        renderWith(<MyRatesPage />);

        expect(await screen.findByText(RATES_CARD_TITLE)).toBeInTheDocument();
        expect(await screen.findByText(EDITABLE_TEXT)).toBeInTheDocument();
        expect(screen.getByRole("button", { name: SAVE_BUTTON })).toBeInTheDocument();
    });

    // Issue #493 contrato 1 (R-ACC-70): worker en empresa gestionada solo consulta.
    it("es de solo lectura para un worker en empresa gestionada (isManaged true)", async () => {
        state.companies = [{ id: "company-1", name: COMPANY_NAME, worklogDefinitions: {}, isManaged: true, role: "worker" }];
        setUser({ activeRole: "worker" });

        renderWith(<MyRatesPage />);

        expect(await screen.findByText(READ_ONLY_TEXT)).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: SAVE_BUTTON })).not.toBeInTheDocument();
    });

    // Issue #493 contrato 1: manager edita aunque la empresa sea gestionada.
    it("permite editar a un manager en empresa gestionada (isManaged true)", async () => {
        state.companies = [{ id: "company-1", name: COMPANY_NAME, worklogDefinitions: {}, isManaged: true, role: "manager" }];
        setUser({ activeRole: "manager" });

        renderWith(<MyRatesPage />);

        expect(await screen.findByText(EDITABLE_TEXT)).toBeInTheDocument();
        expect(screen.getByRole("button", { name: SAVE_BUTTON })).toBeInTheDocument();
    });

    // Issue #493 contrato 1: empresa activa sin cargar, formulario de solo lectura.
    it("es de solo lectura si la empresa activa no esta cargada (currentCompany undefined)", async () => {
        state.companies = [];
        setUser();

        renderWith(<MyRatesPage />);

        expect(await screen.findByText(READ_ONLY_TEXT)).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: SAVE_BUTTON })).not.toBeInTheDocument();
    });

    // Issue #493 contrato 1 (#466): la tarjeta de tipos de turno sale con el mismo permiso que antes.
    it("muestra la tarjeta de tipos de turno a un worker en empresa autonoma con un unico miembro activo", async () => {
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

        renderWith(<MyRatesPage />);

        expect(await screen.findByText(WORKLOG_CARD_TITLE)).toBeInTheDocument();
    });

    // Issue #493 contrato 1 (#466, R-ACC-70): la tarjeta de tipos no aparece en empresa gestionada.
    it("oculta la tarjeta de tipos de turno a un worker en empresa gestionada", async () => {
        state.companies = [
            {
                id: "company-1",
                name: COMPANY_NAME,
                worklogDefinitions: {},
                isManaged: true,
                hasSingleActiveMember: true,
                role: "worker",
            },
        ];
        setUser();

        renderWith(<MyRatesPage />);

        expect(await screen.findByText(RATES_CARD_TITLE)).toBeInTheDocument();
        expect(screen.queryByText(WORKLOG_CARD_TITLE)).not.toBeInTheDocument();
    });

    // Issue #493 contrato 1: las tarifas se cargan para la empresa activa.
    it("carga las tarifas de la empresa activa", async () => {
        state.companies = [{ id: "company-1", name: COMPANY_NAME, worklogDefinitions: {}, isManaged: false, role: "worker" }];
        setUser();

        renderWith(<MyRatesPage />);

        expect(await screen.findByText(RATES_CARD_TITLE)).toBeInTheDocument();
        expect(settingsMocks.getUserRates).toHaveBeenCalledWith("company-1");
    });
});
