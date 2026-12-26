import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import UserDetailPage from "@/app/(app)/admin/users/[userId]/page";

const api = vi.hoisted(() => ({
    getUser: vi.fn(),
    getUserCompanies: vi.fn(),
    getWorkLogsPage: vi.fn(),
    deleteWorkLog: vi.fn(),
    updateMemberRates: vi.fn(),
    updateMemberRole: vi.fn(),
    updateMemberStatus: vi.fn(),
    toast: vi.fn(),
}));

vi.mock("next/navigation", () => ({
    useParams: () => ({ userId: "u1" }),
    useRouter: () => ({ back: vi.fn(), push: vi.fn() }),
}));

vi.mock("@/lib/api/users", () => ({
    getUser: api.getUser,
    getUserCompanies: api.getUserCompanies,
}));

vi.mock("@/lib/api/v2/work-log-queries", () => ({
    getWorkLogsPage: api.getWorkLogsPage,
}));

vi.mock("@/lib/api/v2/work-logs", () => ({
    deleteWorkLog: api.deleteWorkLog,
}));

vi.mock("@/lib/api/companies", () => ({
    updateMemberRates: api.updateMemberRates,
    updateMemberRole: api.updateMemberRole,
    updateMemberStatus: api.updateMemberStatus,
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: api.toast }),
}));

// Componentes pesados que no intervienen en la ficha de tarifas.
vi.mock("@/components/admin/user-edit-dialog", () => ({
    UserEditDialog: () => null,
}));

vi.mock("@/components/work-log/user-dialog", () => ({
    UserCreateWorkLogDialog: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

vi.mock("@/components/work-log/work-logs-table", () => ({
    WorkLogsTable: () => null,
}));

// jsdom no implementa ResizeObserver, que usan los componentes Radix (Switch, Tabs).
class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const COMPANY_ID = "c1";
const USER_ID = "u1";
const COMPANY_NAME = "Esqui SL";
const SAVE_BUTTON_NAME = `Actualizar Configuración en ${COMPANY_NAME}`;

// Datos de prueba: el plus "Nocturno" del tipo de turno "default" (etiqueta DEFAULT) tiene importe 12.
const PLUS_VALUE = 12;
const BASE_RATE = 30;
const NEW_BASE_RATE = 45;
// Segundo tipo de turno (sin pluses en la UI): su tarifa no debe perderse al guardar "default".
const TUTORIAL_BASE_RATE = 20;
const TUTORIAL_FESTIVO_VALUE = 7;

function buildCompany() {
    return {
        id: COMPANY_ID,
        name: COMPANY_NAME,
        role: "worker",
        isActiveMember: true,
        isGross: false,
        taxConfig: {},
        worklogDefinitions: {
            default: {
                label: "DEFAULT",
                unit: "hora",
                options: [{ name: "Nocturno", per_unit: false }],
            },
            tutorial: {
                label: "TUTORIAL",
                unit: "hora",
            },
        },
        ratesConfig: {
            default: {
                base_rate: BASE_RATE,
                tax_overrides: {},
                extras: { Nocturno: { value: PLUS_VALUE } },
            },
            tutorial: {
                base_rate: TUTORIAL_BASE_RATE,
                tax_overrides: {},
                extras: { Festivo: { value: TUTORIAL_FESTIVO_VALUE } },
            },
        },
    };
}

function renderPage() {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
    });
    return render(
        <QueryClientProvider client={queryClient}>
            <UserDetailPage />
        </QueryClientProvider>
    );
}

async function openCompaniesTab() {
    // Tabs propio (components/ui/tabs.tsx): el TabsTrigger es un button que activa con onClick.
    const trigger = await screen.findByRole("button", { name: "Empresas & Configuración" });
    fireEvent.click(trigger);
}

describe("Ficha de admin: tarifas por empresa conservan los pluses", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        api.getUser.mockResolvedValue({
            id: USER_ID,
            email: "ana@test.com",
            firstName: "Ana",
            lastName: "Monitora",
            role: "user",
            isActive: true,
        });
        api.getUserCompanies.mockResolvedValue([buildCompany()]);
        api.getWorkLogsPage.mockResolvedValue({ items: [], total: 0 });
        api.updateMemberRates.mockResolvedValue({});
        api.updateMemberRole.mockResolvedValue({});
        api.updateMemberStatus.mockResolvedValue({});
    });

    it("al guardar tarifas envia los pluses existentes junto al nuevo importe base", async () => {
        // R-TAR-17: guardar la tarifa base no debe borrar los extras (pluses) del tipo de turno.
        // R-TAR-19: guardar nunca borra lo que la pantalla no toca.
        renderPage();
        await openCompaniesTab();

        const baseInput = await screen.findByDisplayValue(String(BASE_RATE));
        fireEvent.change(baseInput, { target: { value: String(NEW_BASE_RATE) } });

        const saveButton = screen.getByRole("button", { name: SAVE_BUTTON_NAME });
        await waitFor(() => expect(saveButton).toBeEnabled());
        fireEvent.click(saveButton);

        await waitFor(() => expect(api.updateMemberRates).toHaveBeenCalledTimes(1));

        const [companyId, userId, ratesConfig, isGross] = api.updateMemberRates.mock.calls[0];
        expect(companyId).toBe(COMPANY_ID);
        expect(userId).toBe(USER_ID);
        expect(isGross).toBe(false);
        expect(ratesConfig.default.base_rate).toBe(NEW_BASE_RATE);
        // R-TAR-17: los extras (pluses) se conservan en el payload.
        expect(ratesConfig.default.extras).toEqual({ Nocturno: { value: PLUS_VALUE } });
    });

    it("al guardar el importe de default conserva intactos los pluses de otros tipos de turno", async () => {
        // R-TAR-17: el guardado conserva los extras de cada tipo de turno.
        // R-TAR-19: guardar nunca borra lo que la pantalla no toca (tipo "tutorial" no editado).
        renderPage();
        await openCompaniesTab();

        const baseInput = await screen.findByDisplayValue(String(BASE_RATE));
        fireEvent.change(baseInput, { target: { value: String(NEW_BASE_RATE) } });

        const saveButton = screen.getByRole("button", { name: SAVE_BUTTON_NAME });
        await waitFor(() => expect(saveButton).toBeEnabled());
        fireEvent.click(saveButton);

        await waitFor(() => expect(api.updateMemberRates).toHaveBeenCalledTimes(1));

        const [, , ratesConfig] = api.updateMemberRates.mock.calls[0];
        expect(ratesConfig.tutorial.extras).toEqual({ Festivo: { value: TUTORIAL_FESTIVO_VALUE } });
        expect(ratesConfig.default.extras.Nocturno.value).toBe(PLUS_VALUE);
    });

    it("muestra el importe de cada plus del tipo de turno en la tarjeta de la empresa", async () => {
        // R-TAR-17: el importe de cada plus es editable en la ficha del miembro.
        renderPage();
        await openCompaniesTab();

        expect(await screen.findByText("Pluses de DEFAULT")).toBeInTheDocument();

        const plusInput = screen.getByLabelText(/Nocturno/);
        expect(plusInput).toHaveValue(PLUS_VALUE);
    });

    it("usa el estilo de boton primario y de seccion neutro (sin indigo)", async () => {
        // Criterio de estilo: la ficha usa la variante primaria por defecto (bg-slate-900).
        renderPage();
        await openCompaniesTab();

        const saveButton = await screen.findByRole("button", { name: SAVE_BUTTON_NAME });
        expect(saveButton.className).not.toMatch(/\bbg-indigo-600\b/);
        expect(saveButton.className).toMatch(/\bbg-slate-900\b/);

        for (const heading of ["Membresía", "Tarifas por Turno"]) {
            const h3 = screen.getByText(heading, { selector: "h3" });
            expect(h3.className).not.toMatch(/\btext-indigo-600\b/);
        }
    });
});
