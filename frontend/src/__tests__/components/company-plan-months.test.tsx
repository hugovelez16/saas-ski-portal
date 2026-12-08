import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { toast } = vi.hoisted(() => ({ toast: vi.fn() }));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast }),
}));

vi.mock("@/lib/api/v2/company-plan-months", () => ({
    listCompanyPlanMonths: vi.fn(),
    setCompanyPlanMonth: vi.fn(),
}));

import { CompanyPlanMonths } from "@/components/admin/company-plan-months";
import { listCompanyPlanMonths, setCompanyPlanMonth } from "@/lib/api/v2/company-plan-months";

const COMPANY_ID = "c-1";

function renderComponent() {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={client}>
            <CompanyPlanMonths companyId={COMPANY_ID} />
        </QueryClientProvider>
    );
}

describe("CompanyPlanMonths", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        vi.useFakeTimers({ toFake: ["Date"] });
        // Fecha fija: 8 de diciembre de 2026 (hora local).
        vi.setSystemTime(new Date(2026, 11, 8, 10, 0, 0));
    });

    afterEach(() => {
        vi.useRealTimers();
    });

    it("muestra 12 meses desde el mes actual con el estado devuelto por el GET", async () => {
        vi.mocked(listCompanyPlanMonths).mockResolvedValue([
            { month: "2026-12-01", is_active: true, updated_at: "2026-12-08T10:00:00Z" },
            { month: "2027-02-01", is_active: true, updated_at: "2026-12-08T10:00:00Z" },
        ]);

        renderComponent();

        const switches = await screen.findAllByRole("switch");
        expect(switches).toHaveLength(12);

        expect(screen.getByRole("switch", { name: "Activo en diciembre 2026" })).toHaveAttribute("aria-checked", "true");
        expect(screen.getByRole("switch", { name: "Activo en enero 2027" })).toHaveAttribute("aria-checked", "false");
        expect(screen.getByRole("switch", { name: "Activo en febrero 2027" })).toHaveAttribute("aria-checked", "true");
        expect(screen.getByRole("switch", { name: "Activo en noviembre 2027" })).toHaveAttribute("aria-checked", "false");
        expect(screen.queryByRole("switch", { name: /noviembre 2026/ })).toBeNull();
        expect(listCompanyPlanMonths).toHaveBeenCalledWith(COMPANY_ID);
    });

    it("al cambiar un interruptor llama al cliente con el dia 1 del mes y el valor nuevo", async () => {
        vi.mocked(listCompanyPlanMonths).mockResolvedValue([]);
        vi.mocked(setCompanyPlanMonth).mockResolvedValue({
            month: "2027-01-01",
            is_active: true,
            updated_at: "2026-12-08T10:00:00Z",
        });

        renderComponent();

        const toggle = await screen.findByRole("switch", { name: "Activo en enero 2027" });
        fireEvent.click(toggle);

        await waitFor(() => {
            expect(setCompanyPlanMonth).toHaveBeenCalledWith(COMPANY_ID, "2027-01-01", true);
        });
        await waitFor(() => {
            expect(screen.getByRole("switch", { name: "Activo en enero 2027" })).toHaveAttribute("aria-checked", "true");
        });
        expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: expect.any(String) }));
        expect(toast).not.toHaveBeenCalledWith(expect.objectContaining({ variant: "destructive" }));
    });

    it("si la API falla al guardar muestra un aviso de error y no cambia el interruptor", async () => {
        vi.mocked(listCompanyPlanMonths).mockResolvedValue([]);
        vi.mocked(setCompanyPlanMonth).mockRejectedValue(new Error("Network Error"));

        renderComponent();

        const toggle = await screen.findByRole("switch", { name: "Activo en marzo 2027" });
        fireEvent.click(toggle);

        await waitFor(() => {
            expect(toast).toHaveBeenCalledWith(expect.objectContaining({ variant: "destructive" }));
        });
        expect(screen.getByRole("switch", { name: "Activo en marzo 2027" })).toHaveAttribute("aria-checked", "false");
    });

    it("si el GET falla muestra un aviso de error", async () => {
        vi.mocked(listCompanyPlanMonths).mockRejectedValue(new Error("Network Error"));

        renderComponent();

        expect(await screen.findByRole("alert")).toHaveTextContent("No se han podido cargar los meses activos");
    });
});
