import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@/lib/api/v2/usage", () => ({
    getCompanyUsage: vi.fn(),
    getUsageReport: vi.fn(),
}));

import { UsagePanel } from "@/components/manager/usage-panel";
import { getCompanyUsage, type UsagePanel as UsagePanelData } from "@/lib/api/v2/usage";
import { formatCurrency } from "@/lib/utils";

const COMPANY_ID = "c-1";

function renderComponent(companyId: string = COMPANY_ID) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={client}>
            <UsagePanel companyId={companyId} />
        </QueryClientProvider>
    );
}

const COMMERCIAL: UsagePanelData = {
    month: "2026-12",
    plan: "Pista Azul",
    plan_kind: "commercial",
    monthly_fee: 147,
    included_monitors: 10,
    included_managers: 1,
    peak_monitors: 12,
    peak_managers: 1,
    extra_monitors: 2,
    extra_managers: 0,
    extra_cost: 0,
    estimated_total: 147,
};

describe("UsagePanel", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it("muestra el consumo de un plan comercial con picos, incluidos, adicionales e importe", async () => {
        // Contrato #281 (panel de consumo): el manager ve el consumo del mes de su empresa y el importe previsto sin IVA.
        vi.mocked(getCompanyUsage).mockResolvedValue(COMMERCIAL);

        renderComponent();

        expect(await screen.findByText("Consumo del mes")).toBeInTheDocument();
        expect(await screen.findByText("Pista Azul")).toBeInTheDocument();
        expect(screen.getByText("Monitores: 12 (incluidos 10)")).toBeInTheDocument();
        expect(screen.getByText("Responsables: 1 (incluidos 1)")).toBeInTheDocument();
        expect(screen.getByText("Adicionales: 2 monitores")).toBeInTheDocument();
        // formatCurrency usa espacio no separable (U+00A0); el normalizador de Testing Library solo se aplica al DOM.
        expect(screen.getByText(`Importe previsto: ${formatCurrency(147)} (sin IVA)`.replace(/\s/g, " "))).toBeInTheDocument();
        expect(getCompanyUsage).toHaveBeenCalledWith(COMPANY_ID);
    });

    it("muestra 'Adicionales: ninguno' cuando no hay monitores ni responsables extra", async () => {
        // Contrato #281: sin excedente no se muestran adicionales.
        vi.mocked(getCompanyUsage).mockResolvedValue({
            ...COMMERCIAL,
            peak_monitors: 8,
            extra_monitors: 0,
            extra_managers: 0,
            extra_cost: 0,
            estimated_total: 147,
        });

        renderComponent();

        expect(await screen.findByText("Adicionales: ninguno")).toBeInTheDocument();
        expect(screen.queryByText(/Adicionales: \d+ monitor/)).toBeNull();
    });

    it("muestra 'ilimitados' cuando el plan no limita responsables", async () => {
        // Contrato #281: included_managers null equivale a responsables ilimitados.
        vi.mocked(getCompanyUsage).mockResolvedValue({
            ...COMMERCIAL,
            included_managers: null,
            peak_managers: 1,
        });

        renderComponent();

        expect(await screen.findByText("Responsables: 1 (ilimitados)")).toBeInTheDocument();
    });

    it("muestra 'Monitores: sin dato' cuando el pico de monitores es null", async () => {
        // Contrato #281: pico sin dato se indica explicitamente, no como 0.
        vi.mocked(getCompanyUsage).mockResolvedValue({
            ...COMMERCIAL,
            peak_monitors: null,
            extra_monitors: null,
        });

        renderComponent();

        expect(await screen.findByText("Monitores: sin dato")).toBeInTheDocument();
        expect(screen.queryByText(/Monitores: 0/)).toBeNull();
    });

    it("con plan_kind none muestra 'Sin plan asignado' y no muestra importe", async () => {
        // Contrato #281: una empresa sin plan asignado no tiene importe previsto.
        vi.mocked(getCompanyUsage).mockResolvedValue({
            month: "2026-12",
            plan: null,
            plan_kind: "none",
            monthly_fee: null,
            included_monitors: null,
            included_managers: null,
            peak_monitors: null,
            peak_managers: null,
            extra_monitors: null,
            extra_managers: null,
            extra_cost: null,
            estimated_total: null,
        });

        renderComponent();

        expect(await screen.findByText("Sin plan asignado")).toBeInTheDocument();
        expect(screen.queryByText(/Importe previsto/)).toBeNull();
    });

    it("con plan_kind custom muestra el nombre del plan, los picos y que el importe no esta disponible", async () => {
        // Contrato #281: los planes personalizados no tienen importe calculado en la aplicacion.
        vi.mocked(getCompanyUsage).mockResolvedValue({
            month: "2026-12",
            plan: "Plan Pirineos a medida",
            plan_kind: "custom",
            monthly_fee: null,
            included_monitors: null,
            included_managers: null,
            peak_monitors: 4,
            peak_managers: 2,
            extra_monitors: null,
            extra_managers: null,
            extra_cost: null,
            estimated_total: null,
        });

        renderComponent();

        expect(await screen.findByText("Plan Pirineos a medida")).toBeInTheDocument();
        expect(screen.getByText(/Monitores: 4/)).toBeInTheDocument();
        expect(screen.getByText(/Responsables: 2/)).toBeInTheDocument();
        expect(
            screen.getByText("Importe previsto: no disponible para planes personalizados")
        ).toBeInTheDocument();
        expect(screen.queryByText(/EUR/)).toBeNull();
    });

    it("muestra 'Cargando consumo...' mientras la peticion esta en curso", () => {
        // Contrato #281: estado de carga antes de recibir el consumo.
        vi.mocked(getCompanyUsage).mockReturnValue(new Promise<UsagePanelData>(() => {}));

        renderComponent();

        expect(screen.getByText("Cargando consumo...")).toBeInTheDocument();
    });

    it("si la API falla muestra un aviso con role alert", async () => {
        // Contrato #281: error de carga visible para el usuario (cubre 500/red; 401/403 los gestiona el cliente API).
        vi.mocked(getCompanyUsage).mockRejectedValue(new Error("Network Error"));

        renderComponent();

        expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo cargar el consumo");
    });

    it("consulta el consumo de la empresa indicada por la prop y no el de otra", async () => {
        // Contrato #281: el panel solo pide datos de la empresa de su contexto.
        vi.mocked(getCompanyUsage).mockResolvedValue(COMMERCIAL);

        const { unmount } = renderComponent("c-1");
        await screen.findByText("Consumo del mes");
        unmount();

        renderComponent("c-2");
        await screen.findByText("Consumo del mes");

        expect(getCompanyUsage).toHaveBeenNthCalledWith(1, "c-1");
        expect(getCompanyUsage).toHaveBeenNthCalledWith(2, "c-2");
        expect(getCompanyUsage).toHaveBeenCalledTimes(2);
    });
});
