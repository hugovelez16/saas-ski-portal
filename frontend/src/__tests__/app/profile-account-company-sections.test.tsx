import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import ProfilePage from "@/app/(app)/profile/page";

const state = vi.hoisted(() => ({
    user: null as Record<string, unknown> | null,
    companies: {} as Record<string, Record<string, unknown>>,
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
    CalendarFeedSettings: () => <div>Calendar feed settings</div>,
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
    getCompany: vi.fn(async (companyId: string) => state.companies[companyId]),
}));

vi.mock("@/lib/api/users", () => ({
    updateMe: vi.fn(),
    changePassword: vi.fn(),
}));

class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

function renderProfile() {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
    });
    const view = render(
        <QueryClientProvider client={queryClient}>
            <ProfilePage />
        </QueryClientProvider>
    );
    return { ...view, queryClient };
}

function setUser(activeCompanyId?: string) {
    state.user = {
        id: "profile-user",
        firstName: "Ana",
        lastName: "Monitora",
        role: "worker",
        isActive: true,
        activeRole: "worker",
        ...(activeCompanyId ? { activeCompanyId } : {}),
    };
}

describe("ProfilePage: ámbitos de cuenta y empresa", () => {
    beforeEach(() => {
        state.companies = {
            north: { id: "north", name: "Escuela Norte", worklogDefinitions: {}, isManaged: false },
            south: { id: "south", name: "Escuela Sur", worklogDefinitions: {}, isManaged: false },
        };
    });

    it("muestra las dos secciones con empresa activa y su nombre en la cabecera de empresa", async () => {
        setUser("north");

        renderProfile();

        expect(await screen.findByRole("heading", { level: 2, name: "Mi cuenta" })).toBeInTheDocument();
        const companyHeading = await screen.findByRole("heading", { level: 2, name: "En Escuela Norte" });
        expect(companyHeading).toBeInTheDocument();
        expect(within(companyHeading.parentElement!).getByText("Solo esta empresa")).toBeInTheDocument();
        expect(companyHeading).toHaveTextContent("Escuela Norte");
    });

    it("actualiza el nombre de empresa al cambiar la empresa activa y conserva Mi cuenta", async () => {
        setUser("north");
        const { rerender, queryClient } = renderProfile();

        expect(await screen.findByRole("heading", { level: 2, name: "En Escuela Norte" })).toBeInTheDocument();
        state.user = { ...state.user, activeCompanyId: "south" };
        rerender(
            <QueryClientProvider client={queryClient}>
                <ProfilePage />
            </QueryClientProvider>
        );

        expect(await screen.findByRole("heading", { level: 2, name: "En Escuela Sur" })).toBeInTheDocument();
        expect(screen.getByRole("heading", { level: 2, name: "Mi cuenta" })).toBeInTheDocument();
        expect(screen.queryByRole("heading", { level: 2, name: "En Escuela Norte" })).not.toBeInTheDocument();
    });

    it("sin empresa activa solo muestra Mi cuenta y omite los ajustes de empresa", async () => {
        setUser();

        renderProfile();

        expect(await screen.findByRole("heading", { level: 2, name: "Mi cuenta" })).toBeInTheDocument();
        expect(screen.queryByRole("heading", { level: 2, name: /En / })).not.toBeInTheDocument();
        expect(screen.queryByText("Preferencias de avisos")).not.toBeInTheDocument();
        expect(screen.queryByText("Tarifas de la Empresa")).not.toBeInTheDocument();
    });

    it("muestra los textos de ámbito de notificaciones y preferencias de avisos", async () => {
        setUser("north");

        renderProfile();

        expect(await screen.findByText("Este dispositivo recibe avisos de tu cuenta.")).toBeInTheDocument();
        expect(await screen.findByText("Elige qué avisos recibes de Escuela Norte.")).toBeInTheDocument();
    });
});
