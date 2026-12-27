import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Issue #614: la entrada Novedades del menu de escritorio abre las novedades.
const { abrirNovedadesMock } = vi.hoisted(() => ({
  abrirNovedadesMock: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboard",
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: null, logout: vi.fn(), stopImpersonation: vi.fn() }),
}));

vi.mock("@/context/NovedadesContext", () => ({
  useNovedades: () => ({ abrirNovedades: abrirNovedadesMock, hayNovedadesNuevas: false }),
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

import { Sidebar, SidebarProvider } from "@/components/ui/sidebar";

describe("Sidebar: entrada Novedades", () => {
  beforeEach(() => {
    abrirNovedadesMock.mockClear();
  });

  // Issue #614: el boton Novedades llama a abrirNovedades sin argumentos.
  it("el boton Novedades llama a abrirNovedades", () => {
    const queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <SidebarProvider>
          <Sidebar navGroups={[]} />
        </SidebarProvider>
      </QueryClientProvider>,
    );

    const entries = screen.getAllByRole("button", { name: "Novedades" });
    expect(entries.length).toBeGreaterThan(0);

    fireEvent.click(entries[0]);

    expect(abrirNovedadesMock).toHaveBeenCalledTimes(1);
    expect(abrirNovedadesMock).toHaveBeenCalledWith();
  });
});
