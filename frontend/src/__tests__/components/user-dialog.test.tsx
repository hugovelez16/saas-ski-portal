import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { UserDialog } from "@/components/admin/user-dialog";

// jsdom no implementa ResizeObserver, que usan los componentes Radix (Switch).
class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const { mockCreateUser, mockGetCompanies, mockToast } = vi.hoisted(() => ({
    mockCreateUser: vi.fn(),
    mockGetCompanies: vi.fn(),
    mockToast: vi.fn(),
}));

vi.mock("@/lib/api/users", () => ({
    createUser: (...args: any[]) => mockCreateUser(...args),
}));

vi.mock("@/lib/api/companies", () => ({
    getCompanies: (...args: any[]) => mockGetCompanies(...args),
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: mockToast }),
}));

// Stub nativo del Select de shadcn: el Select de Radix no es fiable en jsdom.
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

const COMPANY_ID = "c-1";

const confirmationError = {
    response: {
        status: 409,
        data: {
            detail: "Superas los 10 monitores de tu plan. Este mes se cobrara 9 EUR por cada monitor adicional",
            plan_limit: {
                code: "plan_limit_confirmation_required",
                plan: "pista_verde",
                role: "worker",
                included: 10,
                projected_count: 11,
                extra_members: 1,
                unit_price: 9,
                extra_cost: 9,
                monthly_total: 138,
                projected_peak_monitors: 11,
                projected_peak_managers: 1,
                pending_invitations: 0,
                upgrade_suggestion: null,
            },
        },
    },
};

const createdUser = { id: "u-new", email: "nuevo@example.com", firstName: "Nuevo", lastName: "Usuario" };

function renderDialog() {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    return render(
        <QueryClientProvider client={queryClient}>
            <UserDialog />
        </QueryClientProvider>
    );
}

/** Abre el dialogo, rellena el alta con la empresa indicada y pulsa "Create User". */
async function submitNewUserForCompany(companyId: string) {
    fireEvent.click(screen.getByRole("button", { name: /Add New User/ }));

    fireEvent.change(screen.getByPlaceholderText("e.g. John"), { target: { value: "Nuevo" } });
    fireEvent.change(screen.getByPlaceholderText("e.g. Doe"), { target: { value: "Usuario" } });
    fireEvent.change(screen.getByPlaceholderText("john.doe@example.com"), {
        target: { value: "nuevo@example.com" },
    });

    await screen.findByRole("option", { name: "Escuela Norte" });
    fireEvent.change(screen.getByRole("combobox"), { target: { value: companyId } });

    fireEvent.click(screen.getByRole("button", { name: "Create User" }));
}

describe("UserDialog (alta de usuario con empresa)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockGetCompanies.mockResolvedValue([{ id: COMPANY_ID, name: "Escuela Norte" }]);
        mockCreateUser.mockResolvedValue(createdUser);
    });

    // #288 (D): el 409 de confirmacion abre el aviso de cargo extra y no se da de alta todavia.
    it("abre PlanLimitWarning cuando createUser responde 409 plan_limit_confirmation_required", async () => {
        mockCreateUser.mockRejectedValueOnce(confirmationError);
        renderDialog();

        await submitNewUserForCompany(COMPANY_ID);

        expect(await screen.findByText("Superas el plan Pista Verde")).toBeInTheDocument();
        expect(screen.getByText(confirmationError.response.data.detail)).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Confirmar y continuar" })).toBeInTheDocument();
        expect(mockCreateUser).toHaveBeenCalledTimes(1);
        expect(mockCreateUser.mock.calls[0][0]).toMatchObject({ companyId: COMPANY_ID });
        expect(mockCreateUser.mock.calls[0][0]).not.toHaveProperty("confirmOverLimit");
    });

    // #288 (D): al confirmar se reenvia createUser con confirmOverLimit: true y la misma empresa.
    it("al confirmar reenvia createUser con confirmOverLimit true", async () => {
        mockCreateUser.mockRejectedValueOnce(confirmationError);
        renderDialog();

        await submitNewUserForCompany(COMPANY_ID);
        fireEvent.click(await screen.findByRole("button", { name: "Confirmar y continuar" }));

        await waitFor(() => {
            expect(mockCreateUser).toHaveBeenCalledTimes(2);
        });
        expect(mockCreateUser.mock.calls[1][0]).toMatchObject({
            companyId: COMPANY_ID,
            confirmOverLimit: true,
        });
    });

    // #288 (D): cancelar el aviso no reenvia el alta.
    it("al cancelar el aviso no reenvia createUser", async () => {
        mockCreateUser.mockRejectedValueOnce(confirmationError);
        renderDialog();

        await submitNewUserForCompany(COMPANY_ID);
        fireEvent.click(await screen.findByRole("button", { name: "Cancelar" }));

        await waitFor(() => {
            expect(screen.queryByText("Superas el plan Pista Verde")).not.toBeInTheDocument();
        });
        expect(mockCreateUser).toHaveBeenCalledTimes(1);
    });
});
