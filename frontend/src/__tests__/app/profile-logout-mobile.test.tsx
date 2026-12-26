// Issue #327: en el shell movil el cierre de sesion vive en la hoja "Más", por lo que
// la pagina de perfil no debe duplicar el boton "Logout" de cabecera.

import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import ProfilePage from "@/app/(app)/profile/page";

const authState = vi.hoisted(() => ({
    user: null as Record<string, unknown> | null,
}));

const layoutState = vi.hoisted(() => ({
    mobile: false,
}));

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({ user: authState.user, checkAuth: vi.fn() }),
}));

vi.mock("@/hooks/use-mobile-layout", () => ({
    useMobileLayout: () => layoutState.mobile,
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
    })),
}));

vi.mock("@/lib/api/users", () => ({
    updateMe: vi.fn(),
    changePassword: vi.fn(),
}));

// jsdom no implementa ResizeObserver, que usan los componentes Radix (Switch).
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
    return render(
        <QueryClientProvider client={queryClient}>
            <ProfilePage />
        </QueryClientProvider>
    );
}

describe("ProfilePage: boton Logout segun el shell (#327)", () => {
    beforeEach(() => {
        authState.user = {
            id: "user-1",
            email: "ana@test.com",
            firstName: "Ana",
            lastName: "Monitora",
            role: "worker",
            isActive: true,
            activeCompanyId: "company-1",
        };
    });

    // Issue #327: en el shell movil no hay boton "Logout" en la pagina de perfil.
    it("con useMobileLayout=true no muestra el boton Logout", async () => {
        layoutState.mobile = true;

        renderProfile();

        expect(await screen.findByText("Datos personales")).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Cerrar sesión" })).toBeNull();
    });

    // Issue #327: fuera del shell movil el boton "Logout" sigue disponible.
    it("con useMobileLayout=false muestra el boton Logout", async () => {
        layoutState.mobile = false;

        renderProfile();

        expect(await screen.findByText("Datos personales")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Cerrar sesión" })).toBeInTheDocument();
    });
});
