import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";

const {
    previewInvitation,
    acceptInvitation,
    pushMock,
    replaceMock,
    switchScopeMock,
    logoutMock,
    authState,
    tokenState,
} = vi.hoisted(() => ({
    previewInvitation: vi.fn(),
    acceptInvitation: vi.fn(),
    pushMock: vi.fn(),
    replaceMock: vi.fn(),
    switchScopeMock: vi.fn(),
    logoutMock: vi.fn(),
    authState: { user: null as any, loading: false },
    tokenState: { token: "tok-123" as string | null },
}));

vi.mock("@/lib/api/v2/invitations", () => ({
    previewInvitation,
    acceptInvitation,
}));

const { googleSignInUrlMock } = vi.hoisted(() => ({
    googleSignInUrlMock: vi.fn(),
}));

vi.mock("@/lib/api/v2/auth", () => ({
    googleSignInUrl: googleSignInUrlMock,
}));

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({
        user: authState.user,
        loading: authState.loading,
        switchScope: switchScopeMock,
        logout: logoutMock,
    }),
}));

vi.mock("next/navigation", () => ({
    useRouter: () => ({ push: pushMock, replace: replaceMock, back: vi.fn() }),
    useSearchParams: () => ({
        get: (key: string) => (key === "token" ? tokenState.token : null),
    }),
}));

vi.mock("next/image", () => ({
    default: ({ alt, priority: _priority, ...props }: React.ImgHTMLAttributes<HTMLImageElement> & { priority?: boolean }) => (
        // eslint-disable-next-line @next/next/no-img-element
        <img alt={alt} {...props} />
    ),
}));

import AcceptInvitationPage from "@/app/invitations/accept/page";

describe("AcceptInvitationPage", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        tokenState.token = "tok-123";
        authState.user = null;
        authState.loading = false;
        previewInvitation.mockResolvedValue({
            company_id: "c-1",
            company_name: "Escuela Sierra",
            status: "pending",
            expires_at: "2026-12-05T12:00:00Z",
        });
    });

    it("sin sesion muestra empresa y guia a iniciar sesion con retorno", async () => {
        render(<AcceptInvitationPage />);

        expect(await screen.findByText("Escuela Sierra")).toBeInTheDocument();
        const btn = screen.getByRole("button", { name: "Iniciar sesion para aceptar" });
        fireEvent.click(btn);

        expect(pushMock).toHaveBeenCalledWith(
            `/login?next=${encodeURIComponent("/invitations/accept?token=tok-123")}`
        );
    });

    it("con sesion valida acepta la invitacion y permite entrar en la empresa", async () => {
        authState.user = { id: "u-1", email: "monitor@sierra.es" };
        acceptInvitation.mockResolvedValue({
            company_id: "c-1",
            company_name: "Escuela Sierra",
            membership: { user_id: "u-1", company_id: "c-1", role: "worker", is_active: true },
        });

        render(<AcceptInvitationPage />);

        const acceptBtn = await screen.findByRole("button", { name: "Aceptar invitacion" });
        fireEvent.click(acceptBtn);

        await waitFor(() => {
            expect(acceptInvitation).toHaveBeenCalledWith("tok-123");
        });
        expect(await screen.findByText("Invitacion aceptada")).toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: "Entrar en Escuela Sierra" }));
        expect(switchScopeMock).toHaveBeenCalledWith("c-1");
    });

    it("muestra mensaje especifico y opcion de cambiar cuenta ante error de otro correo", async () => {
        authState.user = { id: "u-2", email: "otro@sierra.es" };
        acceptInvitation.mockRejectedValue({
            response: { status: 403, data: { detail: "Esta invitacion es para otro correo" } },
        });

        render(<AcceptInvitationPage />);

        fireEvent.click(await screen.findByRole("button", { name: "Aceptar invitacion" }));

        expect(await screen.findByText("Esta invitacion es para otro correo")).toBeInTheDocument();
        fireEvent.click(screen.getByRole("button", { name: "Cerrar sesion y cambiar de cuenta" }));
        expect(logoutMock).toHaveBeenCalled();
    });

    // R-MEM-23 (invitacion solo para su correo) y R-ACC-80 (alta con verificacion)
    describe("sin sesion: alta de cuenta con la invitacion", () => {
        beforeEach(() => {
            googleSignInUrlMock.mockReturnValue("/api/v2/auth/google/start");
        });

        // R-INV-REG-01: enlace de registro que conserva el retorno a la invitacion
        it("ofrece Crear cuenta con next apuntando a la invitacion", async () => {
            render(<AcceptInvitationPage />);

            await screen.findByText("Escuela Sierra");
            const link = screen.getByRole("link", { name: "Crear cuenta" });
            expect(link).toHaveAttribute(
                "href",
                `/register?next=${encodeURIComponent("/invitations/accept?token=tok-123")}`
            );
        });

        // R-INV-REG-02: alta con Google conserva el retorno a la invitacion
        it("ofrece Continuar con Google con googleSignInUrl del retorno a la invitacion", async () => {
            render(<AcceptInvitationPage />);

            await screen.findByText("Escuela Sierra");
            fireEvent.click(screen.getByRole("button", { name: "Continuar con Google" }));

            expect(googleSignInUrlMock).toHaveBeenCalledWith("/invitations/accept?token=tok-123");
        });

        // Issue #320: el boton de Google muestra la G a la izquierda del texto (icono decorativo)
        it("el boton Continuar con Google contiene el icono de Google", async () => {
            render(<AcceptInvitationPage />);

            await screen.findByText("Escuela Sierra");
            const boton = screen.getByRole("button", { name: "Continuar con Google" });
            expect(within(boton).getByTestId("google-icon")).toBeInTheDocument();
        });

        // R-INV-REG-03: la cuenta debe crearse con el mismo correo de la invitacion
        it("indica que debe registrarse con el mismo correo de la invitacion", async () => {
            render(<AcceptInvitationPage />);

            await screen.findByText("Escuela Sierra");
            expect(screen.getByText(/mismo correo/)).toBeInTheDocument();
        });
    });

    // Issue #757: la pagina de invitacion muestra la flecha Volver; sin historial propio va a /login (sin sesion) o /home (con sesion).
    describe("flecha Volver (#757)", () => {
        beforeEach(() => {
            Object.defineProperty(window.history, "length", { value: 1, configurable: true });
        });

        afterEach(() => {
            delete (window.history as unknown as { length?: number }).length;
        });

        // Issue #757: sin sesion la flecha Volver lleva a /login
        it("sin sesion muestra la flecha Volver y llama a router.replace con /login", async () => {
            authState.user = null;

            render(<AcceptInvitationPage />);

            await screen.findByText("Escuela Sierra");
            fireEvent.click(screen.getByRole("button", { name: "Volver" }));

            expect(replaceMock).toHaveBeenCalledWith("/login");
        });

        // Issue #757: con sesion iniciada la flecha Volver lleva a /home
        it("con sesion muestra la flecha Volver y llama a router.replace con /home", async () => {
            authState.user = { id: "u-1", email: "monitor@sierra.es" };

            render(<AcceptInvitationPage />);

            await screen.findByRole("button", { name: "Aceptar invitacion" });
            fireEvent.click(screen.getByRole("button", { name: "Volver" }));

            expect(replaceMock).toHaveBeenCalledWith("/home");
        });
    });

    // Issue #532: con sesion iniciada y la invitacion sin aceptar, enlace "Ir al inicio" hacia /home.
    describe("enlace Ir al inicio (#532)", () => {
        it('con sesion iniciada y sin aceptar muestra "Ir al inicio" con href /home', async () => {
            authState.user = { id: "u-1", email: "monitor@sierra.es" };

            render(<AcceptInvitationPage />);

            await screen.findByRole("button", { name: "Aceptar invitacion" });
            expect(screen.getByRole("link", { name: "Ir al inicio" })).toHaveAttribute("href", "/home");
        });

        it('sin sesion iniciada no muestra "Ir al inicio"', async () => {
            authState.user = null;

            render(<AcceptInvitationPage />);

            await screen.findByText("Escuela Sierra");
            expect(screen.queryByRole("link", { name: "Ir al inicio" })).not.toBeInTheDocument();
        });

        it('tras aceptar la invitacion "Ir al inicio" ya no se muestra', async () => {
            authState.user = { id: "u-1", email: "monitor@sierra.es" };
            acceptInvitation.mockResolvedValue({
                company_id: "c-1",
                company_name: "Escuela Sierra",
                membership: { user_id: "u-1", company_id: "c-1", role: "worker", is_active: true },
            });

            render(<AcceptInvitationPage />);

            fireEvent.click(await screen.findByRole("button", { name: "Aceptar invitacion" }));
            expect(await screen.findByText("Invitacion aceptada")).toBeInTheDocument();
            expect(screen.queryByRole("link", { name: "Ir al inicio" })).not.toBeInTheDocument();
        });
    });
});
