import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Issue #516: el boton "Añadir Registro" de la tarjeta de hoy debe abrir
// ManagerAddWorkLogDialog; en modo solo lectura (R-ACC-66) no se ofrece.

const authMock = vi.hoisted(() => ({
  user: null as Record<string, unknown> | null,
}));

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: authMock.user }),
}));

vi.mock("@/hooks/useModules", () => ({
  useModules: () => ({ hasModule: () => false, modules: [], isLoading: false }),
}));

vi.mock("@/lib/api/v2/work-log-queries", () => ({ getAllWorkLogs: vi.fn().mockResolvedValue([]) }));
vi.mock("@/lib/api/companies", () => ({
  getCompany: vi.fn().mockResolvedValue({ id: "c1", worklogDefinitions: {} }),
  getCompaniesDetailed: vi.fn().mockResolvedValue([]),
}));
vi.mock("@/lib/api/v2/dashboard", () => ({
  getCompanyDashboardSummary: vi.fn().mockResolvedValue({
    periodMetrics: { totalLogs: 0 },
    workersSummary: [],
  }),
}));

// Cada instancia del dialogo pinta su disparador (children) y un marcador si esta abierta
vi.mock("@/components/work-log/manager-add-log-dialog", () => ({
  ManagerAddWorkLogDialog: ({ open, children }: { open?: boolean; children?: React.ReactNode }) => (
    <div>
      {children}
      {open ? <div data-testid="dialogo-abierto" /> : null}
    </div>
  ),
}));

vi.mock("@/components/manager/dashboard/dashboard-kpis", () => ({ DashboardKpis: () => null }));
vi.mock("@/components/manager/dashboard/dashboard-charts", () => ({ DashboardCharts: () => null }));
vi.mock("@/components/manager/dashboard/dashboard-team-table", () => ({ DashboardTeamTable: () => null }));

import { CompanyDashboard } from "@/components/manager/company-dashboard";

function renderDashboard() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <CompanyDashboard companyId="c1" companyName="Escuela de prueba" />
    </QueryClientProvider>,
  );
}

function usuario(extra: Record<string, unknown> = {}) {
  return {
    id: crypto.randomUUID(),
    activeRole: "manager",
    activeCompanyId: "c1",
    mustChangePassword: false,
    isReadOnlyView: false,
    ...extra,
  };
}

beforeEach(() => {
  authMock.user = usuario();
});

describe("CompanyDashboard: boton Añadir Registro de la tarjeta de hoy (#516)", () => {
  it("el clic en la tarjeta de hoy abre ManagerAddWorkLogDialog", async () => {
    renderDashboard();
    expect(screen.queryByTestId("dialogo-abierto")).toBeNull();

    const botones = await screen.findAllByRole("button", { name: /Añadir Registro/i });
    // Cabecera y tarjeta de hoy: la tarjeta va despues en el DOM
    expect(botones).toHaveLength(2);
    fireEvent.click(botones[1]);

    expect(await screen.findByTestId("dialogo-abierto")).toBeInTheDocument();
  });

  it("en solo lectura no hay boton Añadir Registro ni dialogo", async () => {
    authMock.user = usuario({ isReadOnlyView: true });
    renderDashboard();

    await screen.findByText(/Exportar CSV/i);
    expect(screen.queryByRole("button", { name: /Añadir Registro/i })).toBeNull();
    expect(screen.queryByTestId("dialogo-abierto")).toBeNull();
  });
});
