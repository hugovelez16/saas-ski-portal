import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import React from "react";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@/lib/api/v2/usage", () => ({
    getCompanyUsage: vi.fn(),
    getUsageReport: vi.fn(),
}));

import { UsageReport } from "@/components/admin/usage-report";
import { getUsageReport, type UsageReport as UsageReportData } from "@/lib/api/v2/usage";

function renderComponent() {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={client}>
            <UsageReport />
        </QueryClientProvider>
    );
}

const REPORT_DEC: UsageReportData = {
    month: "2026-12",
    rows: [
        {
            company_id: "c-1",
            company_name: "Escuela Alfa",
            plan: "Pista Verde",
            plan_kind: "commercial",
            month_active: true,
            peak_monitors: 5,
            peak_managers: 2,
        },
        {
            company_id: "c-2",
            company_name: "Escuela Beta",
            plan: null,
            plan_kind: "none",
            month_active: false,
            peak_monitors: null,
            peak_managers: null,
        },
        {
            company_id: "c-3",
            company_name: "Escuela Gamma",
            plan: "Plan Pirineos a medida",
            plan_kind: "custom",
            month_active: null,
            peak_monitors: 3,
            peak_managers: 1,
        },
    ],
};

describe("UsageReport", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        vi.useFakeTimers({ toFake: ["Date"] });
        // Fecha fija: 8 de diciembre de 2026 (hora local).
        vi.setSystemTime(new Date(2026, 11, 8, 10, 0, 0));
    });

    afterEach(() => {
        vi.useRealTimers();
    });

    it("usa el mes actual como valor inicial y pide el informe de ese mes", async () => {
        // Contrato #281 (informe de consumo): solo administracion; se pide por mes (YYYY-MM).
        vi.mocked(getUsageReport).mockResolvedValue(REPORT_DEC);

        renderComponent();

        const input = screen.getByLabelText("Mes");
        expect(input).toHaveAttribute("type", "month");
        expect(input).toHaveValue("2026-12");
        await screen.findByText("Escuela Alfa");
        expect(getUsageReport).toHaveBeenCalledWith("2026-12");
    });

    it("al cambiar el mes vuelve a pedir el informe del mes elegido", async () => {
        // Contrato #281: cambiar el mes recarga el informe para ese mes.
        vi.mocked(getUsageReport).mockResolvedValue(REPORT_DEC);

        renderComponent();
        await screen.findByText("Escuela Alfa");

        fireEvent.change(screen.getByLabelText("Mes"), { target: { value: "2026-11" } });

        expect(await screen.findByLabelText("Mes")).toHaveValue("2026-11");
        expect(getUsageReport).toHaveBeenCalledWith("2026-11");
    });

    it("muestra una tabla con cabeceras y una fila por escuela con los valores formateados", async () => {
        // Contrato #281: una fila por escuela con plan, mes activo y picos.
        vi.mocked(getUsageReport).mockResolvedValue(REPORT_DEC);

        renderComponent();
        await screen.findByText("Escuela Alfa");

        const table = screen.getByRole("table");
        for (const header of ["Escuela", "Plan", "Mes activo", "Monitores (pico)", "Responsables (pico)"]) {
            expect(within(table).getByRole("columnheader", { name: header })).toBeInTheDocument();
        }

        // 1 fila de cabecera + 3 filas de escuelas.
        expect(within(table).getAllByRole("row")).toHaveLength(4);

        const alfa = within(table).getByRole("row", { name: /Escuela Alfa/ });
        expect(within(alfa).getByText("Pista Verde")).toBeInTheDocument();
        expect(within(alfa).getByText("Si")).toBeInTheDocument();
        expect(within(alfa).getByText("5")).toBeInTheDocument();
        expect(within(alfa).getByText("2")).toBeInTheDocument();
    });

    it("muestra 'No' para mes inactivo, 'Sin plan' y 'Sin dato' para valores null", async () => {
        // Contrato #281: mes inactivo, plan ausente y pico sin dato se muestran de forma explicita.
        vi.mocked(getUsageReport).mockResolvedValue(REPORT_DEC);

        renderComponent();
        await screen.findByText("Escuela Beta");

        const table = screen.getByRole("table");
        const beta = within(table).getByRole("row", { name: /Escuela Beta/ });
        expect(within(beta).getByText("Sin plan")).toBeInTheDocument();
        expect(within(beta).getByText("No")).toBeInTheDocument();
        expect(within(beta).getAllByText("Sin dato")).toHaveLength(2);
    });

    it("muestra 'Sin definir' cuando month_active es null", async () => {
        // Contrato #281: estado de mes activo sin definir no se confunde con No.
        vi.mocked(getUsageReport).mockResolvedValue(REPORT_DEC);

        renderComponent();
        await screen.findByText("Escuela Gamma");

        const table = screen.getByRole("table");
        const gamma = within(table).getByRole("row", { name: /Escuela Gamma/ });
        expect(within(gamma).getByText("Sin definir")).toBeInTheDocument();
        expect(within(gamma).getByText("Plan Pirineos a medida")).toBeInTheDocument();
    });

    it("sin escuelas muestra 'No hay escuelas'", async () => {
        // Contrato #281: informe vacio con mensaje explicito.
        vi.mocked(getUsageReport).mockResolvedValue({ month: "2026-12", rows: [] });

        renderComponent();

        expect(await screen.findByText("No hay escuelas")).toBeInTheDocument();
    });

    it("si la API falla muestra un aviso con role alert", async () => {
        // Contrato #281: error de carga visible; 403 (no administrador) lo rechaza el backend.
        vi.mocked(getUsageReport).mockRejectedValue(new Error("Network Error"));

        renderComponent();

        expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo cargar el informe");
    });
});
