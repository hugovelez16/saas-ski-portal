import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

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

import { Sidebar, SidebarProvider } from "@/components/ui/sidebar";

describe("Sidebar: entrada Asistente", () => {
  // #429: la barra lateral de escritorio muestra un enlace "Asistente" que apunta a /help.
  it("el enlace Asistente de la barra lateral de escritorio apunta a /help", () => {
    const queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <SidebarProvider>
          <Sidebar navGroups={[]} />
        </SidebarProvider>
      </QueryClientProvider>,
    );

    const entries = screen.getAllByRole("link", { name: "Asistente" });
    expect(entries.length).toBeGreaterThan(0);
    expect(entries[0]).toHaveAttribute("href", "/help");
  });
});
