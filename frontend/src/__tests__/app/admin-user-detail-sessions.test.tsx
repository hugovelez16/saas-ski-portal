import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import UserDetailPage from "@/app/(app)/admin/users/[userId]/page";

const api = vi.hoisted(() => ({
    getUser: vi.fn(),
    getUserCompanies: vi.fn(),
    getWorkLogsPage: vi.fn(),
    deleteWorkLog: vi.fn(),
    updateMemberRates: vi.fn(),
    updateMemberRole: vi.fn(),
    updateMemberStatus: vi.fn(),
    toast: vi.fn(),
}));

vi.mock("next/navigation", () => ({
    useParams: () => ({ userId: "u1" }),
    useRouter: () => ({ back: vi.fn(), push: vi.fn() }),
}));

vi.mock("@/lib/api/users", () => ({
    getUser: api.getUser,
    getUserCompanies: api.getUserCompanies,
}));

vi.mock("@/lib/api/v2/work-log-queries", () => ({
    getWorkLogsPage: api.getWorkLogsPage,
}));

vi.mock("@/lib/api/v2/work-logs", () => ({
    deleteWorkLog: api.deleteWorkLog,
}));

vi.mock("@/lib/api/companies", () => ({
    updateMemberRates: api.updateMemberRates,
    updateMemberRole: api.updateMemberRole,
    updateMemberStatus: api.updateMemberStatus,
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: api.toast }),
}));

// Componentes pesados que no intervienen en las pestañas de sesiones.
vi.mock("@/components/admin/user-edit-dialog", () => ({
    UserEditDialog: () => null,
}));

vi.mock("@/components/work-log/user-dialog", () => ({
    UserCreateWorkLogDialog: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

vi.mock("@/components/work-log/work-logs-table", () => ({
    WorkLogsTable: () => null,
}));

// La tarjeta de sesiones se sustituye por un marcador que muestra el userId recibido.
vi.mock("@/components/admin/user-sessions-card", () => ({
    UserSessionsCard: ({ userId }: { userId: string }) => (
        <div data-testid="user-sessions-card">{userId}</div>
    ),
}));

// jsdom no implementa ResizeObserver, que usan los componentes Radix (Switch, Tabs).
class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const USER_ID = "u1";

function renderPage() {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
    });
    return render(
        <QueryClientProvider client={queryClient}>
            <UserDetailPage />
        </QueryClientProvider>
    );
}

describe("Ficha de admin: pestaña Sesiones", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        api.getUser.mockResolvedValue({
            id: USER_ID,
            email: "ana@test.com",
            firstName: "Ana",
            lastName: "Monitora",
            role: "user",
            isActive: true,
        });
        api.getUserCompanies.mockResolvedValue([]);
        api.getWorkLogsPage.mockResolvedValue({ items: [], total: 0 });
    });

    it("no monta la tarjeta de sesiones al abrir la ficha", async () => {
        // Las consultas de sesiones se auditan: la tarjeta es perezosa y solo se monta al activar la pestaña.
        renderPage();

        expect(await screen.findByRole("button", { name: "Sesiones" })).toBeInTheDocument();
        expect(screen.queryByTestId("user-sessions-card")).toBeNull();
    });

    it("monta la tarjeta de sesiones con el userId al activar la pestaña Sesiones", async () => {
        // Las consultas de sesiones se auditan: la tarjeta se monta solo al activar la pestaña.
        renderPage();

        const trigger = await screen.findByRole("button", { name: "Sesiones" });
        fireEvent.click(trigger);

        const card = await screen.findByTestId("user-sessions-card");
        expect(card).toHaveTextContent(USER_ID);
    });
});
