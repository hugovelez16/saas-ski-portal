import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import ProfilePage from "@/app/(app)/profile/page";

const authState = vi.hoisted(() => ({
    user: null as Record<string, unknown> | null,
}));

const toastMock = vi.hoisted(() => vi.fn());
const requestPasswordSetupEmailMock = vi.hoisted(() => vi.fn());

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({ user: authState.user, checkAuth: vi.fn() }),
}));

vi.mock("next/navigation", () => ({
    useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: toastMock }),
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
    requestPasswordSetupEmail: requestPasswordSetupEmailMock,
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

describe("ProfilePage", () => {
    beforeEach(() => {
        toastMock.mockReset();
        requestPasswordSetupEmailMock.mockReset();
    });

    it("no muestra el selector de empresa por defecto", async () => {
        authState.user = {
            id: "user-1",
            email: "ana@test.com",
            firstName: "Ana",
            lastName: "Monitora",
            role: "worker",
            isActive: true,
            activeCompanyId: "company-1",
        };

        renderProfile();

        expect(await screen.findByText("Datos personales")).toBeInTheDocument();
        expect(screen.queryByText("Empresa de Inicio (Login)")).not.toBeInTheDocument();
        expect(screen.queryByText("Seleccionar empresa de inicio")).not.toBeInTheDocument();
    });

    it("muestra el pie legal completo en la pagina de ajustes del usuario", async () => {
        authState.user = {
            id: "user-1",
            email: "ana@test.com",
            firstName: "Ana",
            lastName: "Monitora",
            role: "worker",
            isActive: true,
            activeCompanyId: "company-1",
        };

        renderProfile();

        expect(await screen.findByText("Datos personales")).toBeInTheDocument();

        const nav = screen.getByRole("navigation", { name: "Información legal" });
        const links = within(nav).getAllByRole("link");
        expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
            ["Aviso legal", "/aviso-legal"],
            ["Privacidad", "/privacidad"],
            ["Cookies", "/cookies"],
            ["Términos", "/terminos"],
        ]);
    });

    it("muestra el formulario normal de cambio de contrasena cuando hasPassword es true", async () => {
        authState.user = {
            id: "user-1",
            email: "ana@test.com",
            firstName: "Ana",
            lastName: "Monitora",
            role: "worker",
            isActive: true,
            hasPassword: true,
            activeCompanyId: "company-1",
        };

        renderProfile();

        expect(await screen.findByText("Cambiar contraseña")).toBeInTheDocument();
        expect(screen.getByLabelText("Contraseña actual")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Actualizar contraseña" })).toBeInTheDocument();
        expect(screen.queryByText("Crear contraseña")).not.toBeInTheDocument();
    });

    it("muestra el flujo de confirmacion por correo cuando hasPassword es false", async () => {
        requestPasswordSetupEmailMock.mockResolvedValue({ message: "Password setup email sent" });
        authState.user = {
            id: "user-google",
            email: "google@test.com",
            firstName: "Luis",
            lastName: "Google",
            role: "worker",
            isActive: true,
            hasPassword: false,
            activeCompanyId: "company-1",
        };

        renderProfile();

        expect(await screen.findByText("Crear contraseña")).toBeInTheDocument();
        expect(screen.getByText(/inicias sesión con Google/i)).toBeInTheDocument();
        expect(screen.getByText("google@test.com")).toBeInTheDocument();
        expect(screen.queryByLabelText("Contraseña actual")).not.toBeInTheDocument();

        const btn = screen.getByRole("button", { name: "Enviar enlace para crear contraseña" });
        fireEvent.click(btn);

        await waitFor(() => {
            expect(requestPasswordSetupEmailMock).toHaveBeenCalledTimes(1);
        });
        expect(
            await screen.findByText(/Te hemos enviado un enlace a google@test.com/i)
        ).toBeInTheDocument();
    });

    it("deshabilita el envio de enlace en modo solo lectura", async () => {
        authState.user = {
            id: "user-google",
            email: "google@test.com",
            firstName: "Luis",
            lastName: "Google",
            role: "worker",
            isActive: true,
            hasPassword: false,
            isReadOnlyView: true,
            activeCompanyId: "company-1",
        };

        renderProfile();

        const btn = await screen.findByRole("button", { name: "Enviar enlace para crear contraseña" });
        expect(btn).toBeDisabled();
        fireEvent.click(btn);
        expect(requestPasswordSetupEmailMock).not.toHaveBeenCalled();
    });

    it("muestra un aviso de error si falla el envio del enlace de primera contrasena", async () => {
        requestPasswordSetupEmailMock.mockRejectedValue({
            response: { data: { detail: "Demasiadas solicitudes. Inténtalo más tarde." } },
        });
        authState.user = {
            id: "user-google",
            email: "google@test.com",
            firstName: "Luis",
            lastName: "Google",
            role: "worker",
            isActive: true,
            hasPassword: false,
            activeCompanyId: "company-1",
        };

        renderProfile();

        const btn = await screen.findByRole("button", { name: "Enviar enlace para crear contraseña" });
        fireEvent.click(btn);

        await waitFor(() => {
            expect(toastMock).toHaveBeenCalledWith(
                expect.objectContaining({
                    title: "No se pudo enviar el enlace",
                    description: "Demasiadas solicitudes. Inténtalo más tarde.",
                    variant: "destructive",
                })
            );
        });
    });
});
