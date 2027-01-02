import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";

// Issue #447: solo lectura por suplantacion (user.isReadOnlyView === true).
// En ese modo la UI no ofrece escrituras ni flujos de primer uso. Los componentes leen
// useAuth().user?.isReadOnlyView; aqui se controla con un mock de @/context/AuthContext.

const authMock = vi.hoisted(() => ({
  user: null as Record<string, unknown> | null,
}));

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: authMock.user }),
}));

vi.mock("@/hooks/useModules", () => ({
  useModules: () => ({ hasModule: () => false, modules: [], isLoading: false }),
}));

import { DashboardHeaderActions } from "@/components/manager/dashboard/dashboard-header-actions";
import { DashboardTodayCard } from "@/components/manager/dashboard/dashboard-today-card";

const TEXTO_AYUDA_ESCRITURA = "Puedes registrar los partes de hoy o acceder a la planificación interactiva.";
const TEXTO_AYUDA_LECTURA = "Puedes acceder a la planificación interactiva.";

function usuario(extra: Record<string, unknown> = {}) {
  return {
    id: crypto.randomUUID(),
    activeRole: "manager",
    activeCompanyId: crypto.randomUUID(),
    mustChangePassword: false,
    isReadOnlyView: false,
    ...extra,
  };
}

function renderHeader() {
  return render(
    <DashboardHeaderActions
      companyId="c1"
      companyName="Escuela de prueba"
      users={[]}
      onExportCsv={vi.fn()}
      canExport={true}
    />,
  );
}

function renderTodayCard() {
  return render(
    <DashboardTodayCard
      companyId="c1"
      todayLogs={[]}
      members={[]}
      onAddShiftClick={vi.fn()}
    />,
  );
}

beforeEach(() => {
  authMock.user = usuario();
});

describe("DashboardHeaderActions en modo solo lectura (#447)", () => {
  it("con isReadOnlyView no muestra Añadir Registro y mantiene Exportar CSV", () => {
    // R-ACC-66 (#447): suplantacion sin escrituras; la exportacion es lectura
    authMock.user = usuario({ isImpersonated: true, isReadOnlyView: true });
    renderHeader();

    expect(screen.queryByRole("button", { name: /Añadir Registro/i })).toBeNull();
    expect(screen.getByRole("button", { name: /Exportar CSV/i })).toBeInTheDocument();
  });

  it("sin isReadOnlyView muestra Añadir Registro y Exportar CSV", () => {
    // #447 regla: fuera del modo no cambia nada
    renderHeader();

    expect(screen.getByRole("button", { name: /Añadir Registro/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Exportar CSV/i })).toBeInTheDocument();
  });

  it.each(["manager", "worker"])(
    "fuera del modo, el rol %s ve ambas acciones sin cambios",
    (activeRole) => {
      // #447 regla: manager y worker fuera del modo solo lectura
      authMock.user = usuario({ activeRole, isReadOnlyView: false });
      renderHeader();

      expect(screen.getByRole("button", { name: /Añadir Registro/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Exportar CSV/i })).toBeInTheDocument();
    },
  );
});

describe("DashboardTodayCard en modo solo lectura (#447)", () => {
  it("con isReadOnlyView no muestra Añadir Registro y el texto de ayuda es de solo lectura", () => {
    // R-ACC-66 (#447): sin flujo de primer uso de registro en el modo solo lectura
    authMock.user = usuario({ isImpersonated: true, isReadOnlyView: true });
    renderTodayCard();

    expect(screen.queryByRole("button", { name: /Añadir Registro/i })).toBeNull();
    expect(screen.getByText(TEXTO_AYUDA_LECTURA)).toBeInTheDocument();
    expect(screen.queryByText(/registrar los partes/i)).toBeNull();
  });

  it("sin isReadOnlyView muestra Añadir Registro y el texto de ayuda de escritura", () => {
    // #447 regla: fuera del modo, el comportamiento actual se mantiene
    renderTodayCard();

    expect(screen.getByRole("button", { name: /Añadir Registro/i })).toBeInTheDocument();
    expect(screen.getByText(TEXTO_AYUDA_ESCRITURA)).toBeInTheDocument();
  });

  it.each(["manager", "worker"])(
    "fuera del modo, el rol %s ve el texto de escritura y Añadir Registro",
    (activeRole) => {
      // #447 regla: manager y worker fuera del modo solo lectura
      authMock.user = usuario({ activeRole, isReadOnlyView: false });
      renderTodayCard();

      expect(screen.getByRole("button", { name: /Añadir Registro/i })).toBeInTheDocument();
      expect(screen.getByText(TEXTO_AYUDA_ESCRITURA)).toBeInTheDocument();
    },
  );
});
