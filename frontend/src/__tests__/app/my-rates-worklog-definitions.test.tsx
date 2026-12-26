import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import MyRatesPage from "@/app/(app)/my-rates/page";

const state = vi.hoisted(() => ({
    user: null as Record<string, unknown> | null,
    companies: [] as Array<Record<string, unknown>>,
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

vi.mock("@/lib/api/settings", () => ({
    getUserRates: vi.fn(async () => []),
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
}));

// jsdom no implementa ResizeObserver, que usan los componentes Radix (Switch).
class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const CARD_TITLE = "Tipos de turno y pluses";
const COMPANY_NAME = "Escuela Norte";
const READ_ONLY_TEXT = "Consulta las tarifas fijadas por la dirección (Modo gestionado).";

function renderMyRates() {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
    });
    return render(
        <QueryClientProvider client={queryClient}>
            <MyRatesPage />
        </QueryClientProvider>
    );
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

describe("MyRatesPage: tarjeta de tipos de turno y pluses (#466)", () => {
    beforeEach(() => {
        state.companies = [];
    });

    // Issue #466 (R-ACC-71): worker de empresa autonoma unico miembro activo ve la tarjeta
    it("muestra la tarjeta a un worker en empresa autonoma con un unico miembro activo", async () => {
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

        renderMyRates();

        expect(await screen.findByText(CARD_TITLE)).toBeInTheDocument();
        // La tarjeta de tipos no arrastra las secciones de administracion de empresa
        expect(screen.queryByText("Tasas de Impuestos (Default)")).not.toBeInTheDocument();
        expect(screen.queryByText("Ajustes de Empresa")).not.toBeInTheDocument();
    });

    // Issue #466: empresa gestionada, el worker no edita tipos (R-ACC-70)
    it("oculta la tarjeta a un worker en empresa gestionada", async () => {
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
        setUser({ activeRole: "worker" });

        renderMyRates();

        expect((await screen.findAllByText(COMPANY_NAME)).length).toBeGreaterThan(0);
        expect(screen.queryByText(CARD_TITLE)).not.toBeInTheDocument();
    });

    // Issue #466: con varios miembros activos el worker autonomo no edita tipos
    it("oculta la tarjeta a un worker autonomo con varios miembros activos", async () => {
        state.companies = [
            {
                id: "company-1",
                name: COMPANY_NAME,
                worklogDefinitions: {},
                isManaged: false,
                hasSingleActiveMember: false,
                role: "worker",
            },
        ];
        setUser();

        renderMyRates();

        expect((await screen.findAllByText(COMPANY_NAME)).length).toBeGreaterThan(0);
        expect(screen.queryByText(CARD_TITLE)).not.toBeInTheDocument();
    });

    // Issue #466: indicador ausente en la empresa, la tarjeta no se muestra
    it("oculta la tarjeta si hasSingleActiveMember esta ausente", async () => {
        state.companies = [
            {
                id: "company-1",
                name: COMPANY_NAME,
                worklogDefinitions: {},
                isManaged: false,
                role: "worker",
            },
        ];
        setUser();

        renderMyRates();

        expect((await screen.findAllByText(COMPANY_NAME)).length).toBeGreaterThan(0);
        expect(screen.queryByText(CARD_TITLE)).not.toBeInTheDocument();
    });

    // Issue #466: sin empresa cargada no hay tarjeta
    it("oculta la tarjeta si la empresa activa no esta cargada", async () => {
        state.companies = [];
        setUser();

        renderMyRates();

        expect(await screen.findByText(READ_ONLY_TEXT)).toBeInTheDocument();
        expect(screen.queryByText(CARD_TITLE)).not.toBeInTheDocument();
    });

    // Vista de solo lectura (ver como / suplantacion): ningun can* activo, sin tarjeta
    it("oculta la tarjeta en vista de solo lectura aunque la empresa sea autonoma y unica", async () => {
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
        setUser({ isReadOnlyView: true });

        renderMyRates();

        expect((await screen.findAllByText(COMPANY_NAME)).length).toBeGreaterThan(0);
        expect(screen.queryByText(CARD_TITLE)).not.toBeInTheDocument();
    });

    // #556: la primera tarjeta es la de tarifas y los tipos van despues en un desplegable cerrado
    it("muestra las tarifas antes que los tipos de turno y el desplegable va cerrado si ya hay tipos", async () => {
        state.companies = [
            {
                id: "company-1",
                name: COMPANY_NAME,
                worklogDefinitions: { particular: { label: "Particular", unit: "hours", options: [], is_active: true } },
                isManaged: false,
                hasSingleActiveMember: true,
                role: "worker",
            },
        ];
        setUser();

        renderMyRates();

        const trigger = await screen.findByRole("button", { name: CARD_TITLE });
        const ratesTitle = screen.getByText("Tarifas de la empresa");
        expect(ratesTitle.compareDocumentPosition(trigger) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
        expect(trigger).toHaveAttribute("aria-expanded", "false");
    });

    // #556: empresa recien creada sin tipos, el desplegable se abre solo
    it("abre el desplegable cuando la empresa no tiene tipos de turno", async () => {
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

        renderMyRates();

        expect(await screen.findByRole("button", { name: CARD_TITLE })).toHaveAttribute("aria-expanded", "true");
    });
});
