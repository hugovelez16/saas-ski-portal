import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { openSupportReportMock } = vi.hoisted(() => ({
  openSupportReportMock: vi.fn(),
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
  useSupportReport: () => ({ openSupportReport: openSupportReportMock }),
}));

import { Sidebar, SidebarProvider } from "@/components/ui/sidebar";

describe("Sidebar: entrada Soporte", () => {
  beforeEach(() => {
    openSupportReportMock.mockClear();
  });

  // #94:la entrada Soporte abre el dialogo manual sin argumentos.
  it("el boton Soporte llama a openSupportReport sin argumentos", () => {
    const queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <SidebarProvider>
          <Sidebar navGroups={[]} />
        </SidebarProvider>
      </QueryClientProvider>,
    );

    const entries = screen.getAllByRole("button", { name: "Soporte" });
    expect(entries.length).toBeGreaterThan(0);

    fireEvent.click(entries[0]);

    expect(openSupportReportMock).toHaveBeenCalledTimes(1);
    expect(openSupportReportMock).toHaveBeenCalledWith();
  });
});
