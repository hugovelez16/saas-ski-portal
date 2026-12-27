import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import MyRatesPage from "@/app/(app)/my-rates/page";

// Issue #563: aviso de pluses sin importe en la tarjeta "Tarifas de la empresa".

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

// jsdom no implementa ResizeObserver, que usan los componentes Radix (Switch).
class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const COMPANY_NAME = "Escuela Norte";
const RATES_LABEL = "Tarifa para Tarde (€)";
const WARNING_TESTID = "extras-missing-warning";
const WARNING_PREFIX = "Pluses sin importe: ";
const EXTRA_INPUT_ID = "extra-tarde-Nocturnidad";
const SAVE_BUTTON = "Guardar tarifas";
const SUCCESS_TITLE = "Tarifas actualizadas correctamente";

function renderWith(ui: React.ReactElement) {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
    });
    return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
}

// #515: los inputs se pintan antes de que el efecto haga reset con las tarifas;
// no leer ni editar el formulario hasta ver el valor cargado.
async function waitForLoadedValue(label: string | RegExp, value: string) {
    await waitFor(() => { expect((screen.getByLabelText(label) as HTMLInputElement).value).toBe(value); });
    return screen.getByLabelText(label) as HTMLInputElement;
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

// Empresa autonoma (el worker puede editar tarifas) con un tipo "Tarde" que tiene el plus "Nocturnidad".
function setCompany() {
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

describe("MyRatesPage: aviso de pluses sin importe (#563)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        settingsMocks.updateUserRates.mockResolvedValue({});
        setCompany();
        setUser();
    });

    // Issue #563 (R-TAR-17): plus sin importe en el valor actual -> aviso visible con role alert
    it("muestra el aviso con el plus sin importe cuando el usuario puede editar", async () => {
        setMember({ tarde: { base_rate: 12 } });

        renderWith(<MyRatesPage />);

        // Espera a que el formulario cargue antes de comprobar el aviso
        await waitForLoadedValue(RATES_LABEL, "12");

        const warning = await screen.findByTestId(WARNING_TESTID);
        expect(warning).toHaveAttribute("role", "alert");
        expect(warning).toHaveTextContent(`${WARNING_PREFIX}Tarde: Nocturnidad`);
    });

    // Issue #563 (R-TAR-17): plus con importe guardado > 0 -> sin aviso
    it("no muestra el aviso cuando el plus tiene importe guardado", async () => {
        setMember({
            tarde: {
                base_rate: 12,
                extras: { Nocturnidad: { value: 3 } },
            },
        });

        renderWith(<MyRatesPage />);

        await waitForLoadedValue(RATES_LABEL, "12");
        expect(screen.queryByTestId(WARNING_TESTID)).not.toBeInTheDocument();
    });

    // Issue #563: fijar un importe en el campo del plus quita el aviso
    it("desaparece al escribir un importe en el campo del plus", async () => {
        setMember({ tarde: { base_rate: 12 } });

        renderWith(<MyRatesPage />);

        await waitForLoadedValue(RATES_LABEL, "12");
        expect(await screen.findByTestId(WARNING_TESTID)).toBeInTheDocument();

        const extraInput = document.getElementById(EXTRA_INPUT_ID) as HTMLInputElement | null;
        expect(extraInput).not.toBeNull();
        fireEvent.change(extraInput as HTMLInputElement, { target: { value: "5" } });

        await waitFor(() => {
            expect(screen.queryByTestId(WARNING_TESTID)).not.toBeInTheDocument();
        });
    });

    // Issue #563: guardar con plus sin importe no se bloquea y el toast de exito lleva la lista
    it("guarda con plus sin importe y el toast de exito incluye la descripcion", async () => {
        setMember({ tarde: { base_rate: 12 } });

        renderWith(<MyRatesPage />);

        const rateInput = await waitForLoadedValue(RATES_LABEL, "12");
        // Cambio en la tarifa base para que el formulario quede sucio y el boton este activo
        fireEvent.change(rateInput, { target: { value: "15" } });

        const saveButton = screen.getByRole("button", { name: SAVE_BUTTON });
        await waitFor(() => expect(saveButton).not.toBeDisabled());
        fireEvent.click(saveButton);

        await waitFor(() => {
            expect(settingsMocks.updateUserRates).toHaveBeenCalledTimes(1);
        });
        expect(settingsMocks.updateUserRates.mock.calls[0][0]).toBe("company-1");

        await waitFor(() => {
            expect(toastMock.toast).toHaveBeenCalledWith(
                expect.objectContaining({
                    title: SUCCESS_TITLE,
                    description: expect.stringContaining("Pluses sin importe"),
                })
            );
        });
        expect(toastMock.toast).not.toHaveBeenCalledWith(
            expect.objectContaining({ variant: "destructive" })
        );
    });
});
