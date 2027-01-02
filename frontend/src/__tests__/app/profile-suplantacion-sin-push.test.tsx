import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import ProfilePage from "@/app/(app)/profile/page";

// Issue #517: en suplantacion (modo solo lectura) /profile no ofrece suscribir el
// dispositivo ni guardar preferencias de avisos (R-ACC-66, R-ACC-101).

const state = vi.hoisted(() => ({
    user: null as Record<string, unknown> | null,
}));

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({ user: state.user, checkAuth: vi.fn() }),
}));

vi.mock("next/navigation", () => ({
    useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: vi.fn() }),
}));

vi.mock("@/components/auth/two-factor-card", () => ({
    TwoFactorCard: () => null,
}));

vi.mock("@/components/calendar-feed/calendar-feed-settings", () => ({
    CalendarFeedSettings: () => null,
}));

vi.mock("@/components/push/push-settings", () => ({
    PushSettings: () => <div>Push settings</div>,
}));

vi.mock("@/components/push/push-preferences", () => ({
    PushPreferences: () => <div>Push preferences</div>,
}));

vi.mock("@/lib/api/settings", () => ({
    getUserRates: vi.fn(async () => []),
    updateUserRates: vi.fn(),
    getCompanies: vi.fn(async () => []),
}));

vi.mock("@/lib/api/companies", () => ({
    getCompany: vi.fn(async () => ({
        id: "company-1",
        name: "Escuela Norte",
        worklogDefinitions: {},
        isManaged: false,
        role: "worker",
    })),
    getWorklogDefinitionsUsage: vi.fn(async () => ({})),
    updateWorklogDefinitions: vi.fn(),
}));

vi.mock("@/lib/api/users", () => ({
    updateMe: vi.fn(),
    changePassword: vi.fn(),
    requestPasswordSetupEmail: vi.fn(),
}));

class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

function setUser(overrides: Record<string, unknown> = {}) {
    state.user = {
        id: "user-1",
        email: "ana@test.com",
        firstName: "Ana",
        lastName: "Monitora",
        role: "user",
        isActive: true,
        activeCompanyId: "company-1",
        activeRole: "worker",
        ...overrides,
    };
}

function renderPage() {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
    });
    return render(
        <QueryClientProvider client={queryClient}>
            <ProfilePage />
        </QueryClientProvider>,
    );
}

describe("ProfilePage: notificaciones en suplantacion (#517)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it("en solo lectura no muestra PushSettings ni PushPreferences", async () => {
        setUser({ isImpersonated: true, isReadOnlyView: true });

        renderPage();

        expect(await screen.findByRole("heading", { level: 2, name: "Mi cuenta" })).toBeInTheDocument();
        expect(await screen.findByRole("heading", { level: 2, name: "En Escuela Norte" })).toBeInTheDocument();
        expect(screen.queryByText("Push settings")).not.toBeInTheDocument();
        expect(screen.queryByText("Push preferences")).not.toBeInTheDocument();
        expect(screen.queryByText("Notificaciones")).not.toBeInTheDocument();
        expect(screen.queryByText("Preferencias de avisos")).not.toBeInTheDocument();
    });

    it("fuera de solo lectura muestra PushSettings y PushPreferences", async () => {
        setUser({ isReadOnlyView: false });

        renderPage();

        expect(await screen.findByText("Push settings")).toBeInTheDocument();
        expect(await screen.findByText("Push preferences")).toBeInTheDocument();
    });
});
