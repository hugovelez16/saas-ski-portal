import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { startMock, startAtStepMock } = vi.hoisted(() => ({
  startMock: vi.fn(),
  startAtStepMock: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboard",
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: null, logout: vi.fn(), stopImpersonation: vi.fn() }),
}));

vi.mock("@/lib/api/companies", () => ({
  getMyCompanies: vi.fn().mockResolvedValue([]),
}));

vi.mock("@/components/auth/scope-selection-dialog", () => ({
  ScopeSelectionDialog: () => null,
}));

vi.mock("@/components/support/support-report-context", () => ({
  useSupportReport: () => ({ openSupportReport: vi.fn() }),
}));

vi.mock("@/components/help/tutorial", () => ({
  useTutorial: () => ({ start: startMock, startAtStep: startAtStepMock }),
}));

import { Sidebar, SidebarProvider } from "@/components/ui/sidebar";

function renderSidebar() {
  const queryClient = new QueryClient();
  render(
    <QueryClientProvider client={queryClient}>
      <SidebarProvider>
        <Sidebar navGroups={[]} />
      </SidebarProvider>
    </QueryClientProvider>,
  );
}

describe("Sidebar: entrada Tutorial", () => {
  beforeEach(() => {
    startMock.mockClear();
    startAtStepMock.mockClear();
  });

  // Issue #625: la entrada Tutorial del menu lateral llama a start() del tutorial una vez.
  it("el boton Tutorial llama a start una vez", () => {
    renderSidebar();

    const entries = screen.getAllByRole("button", { name: "Tutorial" });
    expect(entries.length).toBeGreaterThan(0);

    fireEvent.click(entries[0]);

    expect(startMock).toHaveBeenCalledTimes(1);
    expect(startAtStepMock).not.toHaveBeenCalled();
  });

  // Issue #625: en el cajon movil, Tutorial cierra el cajon y llama a start tras un setTimeout(0).
  it("en el cajon movil, Tutorial cierra el cajon y llama a start una vez", async () => {
    renderSidebar();

    // El disparador del cajon no tiene nombre accesible: es el unico boton con icono de menu.
    const disparador = document.querySelector("svg.lucide-menu")?.closest("button");
    expect(disparador).not.toBeNull();
    fireEvent.click(disparador as HTMLButtonElement);

    const cajon = screen.getAllByRole("button", { name: "Tutorial" });
    const filaMovil = cajon.find((b) => !b.hasAttribute("aria-label"));
    expect(filaMovil).toBeDefined();

    fireEvent.click(filaMovil as HTMLButtonElement);

    // El cajon se cierra: solo queda la entrada de escritorio.
    await waitFor(() => expect(screen.getAllByRole("button", { name: "Tutorial" })).toHaveLength(1));
    await waitFor(() => expect(startMock).toHaveBeenCalledTimes(1));
  });
});
