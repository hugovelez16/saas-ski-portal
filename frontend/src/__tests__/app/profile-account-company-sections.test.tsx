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

// Issue #468: avisos de plataforma (solo administrador) dentro de Mi cuenta.
vi.mock("@/lib/api/admin-notification-preferences", () => ({
    getAdminNotificationPreferences: vi.fn(async () => ({
        pushEnabled: true,
        pushSupportReports: true,
        pushRegistrations: true,
        pushOperationalAlerts: true,
        emailSupportReports: true,
        emailOperationalAlerts: true,
        quietHours: null,
        consentAt: null,
        consentRevokedAt: null,
    })),
    saveAdminNotificationPreferences: vi.fn(),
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

    it("con usuario admin muestra Avisos de plataforma dentro de Mi cuenta", async () => {
        // Issue #468: el bloque de avisos de plataforma pertenece a la seccion de cuenta, no a la de empresa
        setUser("north");
        state.user = { ...state.user, role: "admin", activeRole: "admin" };

        renderProfile();

        const cuenta = await screen.findByRole("region", { name: "Mi cuenta" });
        expect(await within(cuenta).findByText("Avisos de plataforma")).toBeInTheDocument();
    });

    it("con usuario no admin no muestra Avisos de plataforma", async () => {
        // Issue #468: el bloque solo aplica a administradores
        setUser("north");

        renderProfile();

        expect(await screen.findByRole("heading", { level: 2, name: "Mi cuenta" })).toBeInTheDocument();
        expect(screen.queryByText("Avisos de plataforma")).not.toBeInTheDocument();
    });
});
