import { describe, it, expect, vi } from "vitest";
import React from "react";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Issue #547: al cambiar de empresa activa, la configuracion se remonta y no arrastra el borrador anterior.

const auth = vi.hoisted(() => ({ companyId: "c-1" }));

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: { activeCompanyId: auth.companyId }, loading: false }),
}));
vi.mock("@/hooks/use-permissions", () => ({
  usePermissions: () => ({ isPlatformAdmin: false, role: "worker", isReadOnlyView: false }),
}));
vi.mock("@/lib/api/companies", () => ({ getCompany: vi.fn(() => new Promise(() => {})) }));
vi.mock("@/components/push/notification-settings", () => ({ NotificationSettings: () => null }));
vi.mock("@/components/admin/company-configuration-tab", () => ({
  CompanyConfigurationTab: ({ company }: { company: { id: string } }) => {
    const [alMontar] = React.useState(company.id);
    return <p data-testid="configuracion">{alMontar}</p>;
  },
}));

import ManagerSettingsPage from "@/app/(app)/manager/settings/page";

describe("ManagerSettingsPage", () => {
  it("remonta la configuracion al cambiar de empresa", () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
    client.setQueryData(["company", "c-1"], { id: "c-1" });
    client.setQueryData(["company", "c-2"], { id: "c-2" });
    const pagina = () => (
      <QueryClientProvider client={client}>
        <ManagerSettingsPage />
      </QueryClientProvider>
    );

    auth.companyId = "c-1";
    const { rerender } = render(pagina());
    auth.companyId = "c-2";
    rerender(pagina());

    expect(screen.getByTestId("configuracion")).toHaveTextContent("c-2");
  });
});
