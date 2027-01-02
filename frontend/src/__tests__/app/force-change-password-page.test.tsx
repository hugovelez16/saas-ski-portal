import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import ForceChangePasswordPage from "@/app/(app)/force-change-password/page";

const authState = vi.hoisted(() => ({
    user: null as Record<string, unknown> | null,
}));

const toastMock = vi.hoisted(() => vi.fn());
const logoutMock = vi.hoisted(() => vi.fn());
const requestPasswordSetupEmailMock = vi.hoisted(() => vi.fn());
const changePasswordMock = vi.hoisted(() => vi.fn());

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({ user: authState.user, checkAuth: vi.fn(), logout: logoutMock }),
}));

vi.mock("next/navigation", () => ({
    useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: toastMock }),
}));

vi.mock("@/lib/api/users", () => ({
    changePassword: changePasswordMock,
    requestPasswordSetupEmail: requestPasswordSetupEmailMock,
}));

// jsdom no implementa ResizeObserver, que usan los componentes Radix.
class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const LABEL_CURRENT = "Contraseña Temporal / Actual";
const LABEL_NEW = "Nueva Contraseña";
const BUTTON_SEND_LINK = "Enviar enlace para crear contraseña";

function setUser(overrides: Record<string, unknown>) {
    authState.user = {
        id: "user-1",
        email: "ana@test.com",
        firstName: "Ana",
        lastName: "Monitora",
        role: "worker",
        isActive: true,
        activeCompanyId: "company-1",
        mustChangePassword: true,
        ...overrides,
    };
}

describe("ForceChangePasswordPage (#588)", () => {
    beforeEach(() => {
        toastMock.mockReset();
        logoutMock.mockReset();
        requestPasswordSetupEmailMock.mockReset();
        changePasswordMock.mockReset();
    });

    // #588 (R-ACC-104, R-ACC-107): un usuario sin contrasena propia (p. ej. alta por Google) no tiene contrasena temporal que introducir
    it("con hasPassword false no muestra campos de contrasena y ofrece enviar el enlace", async () => {
        setUser({ hasPassword: false });
        requestPasswordSetupEmailMock.mockResolvedValue({ message: "Password setup email sent" });

        render(<ForceChangePasswordPage />);

        expect(screen.queryByText(LABEL_CURRENT)).not.toBeInTheDocument();
        expect(screen.queryByText(LABEL_NEW)).not.toBeInTheDocument();
        expect(document.querySelectorAll('input[type="password"]')).toHaveLength(0);
        expect(screen.getByRole("button", { name: BUTTON_SEND_LINK })).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Cerrar Sesión" })).toBeInTheDocument();
    });

    // #588: al pulsar el boton se pide el correo una sola vez y se confirma al usuario
    it("con hasPassword false al pulsar el boton pide el correo una vez y muestra 'Revisa tu correo'", async () => {
        setUser({ hasPassword: false });
        requestPasswordSetupEmailMock.mockResolvedValue({ message: "Password setup email sent" });

        render(<ForceChangePasswordPage />);

        fireEvent.click(screen.getByRole("button", { name: BUTTON_SEND_LINK }));

        await waitFor(() => {
            expect(requestPasswordSetupEmailMock).toHaveBeenCalledTimes(1);
        });
        expect(await screen.findByText(/Revisa tu correo/)).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Cerrar Sesión" })).toBeInTheDocument();
    });

    // #588: si el envio falla se avisa con un toast destructivo y el boton sigue disponible para reintentar
    it("con hasPassword false si falla el envio muestra toast destructivo y mantiene el boton", async () => {
        setUser({ hasPassword: false });
        requestPasswordSetupEmailMock.mockRejectedValue({ response: { data: { detail: "x" } } });

        render(<ForceChangePasswordPage />);

        fireEvent.click(screen.getByRole("button", { name: BUTTON_SEND_LINK }));

        await waitFor(() => {
            expect(toastMock).toHaveBeenCalledWith(
                expect.objectContaining({
                    variant: "destructive",
                    description: "x",
                })
            );
        });
        expect(screen.getByRole("button", { name: BUTTON_SEND_LINK })).toBeInTheDocument();
    });

    // #588 regresion: con contrasena propia (hasPassword true) se mantiene el formulario actual
    it("con hasPassword true muestra el formulario de cambio de contrasena", () => {
        setUser({ hasPassword: true });

        render(<ForceChangePasswordPage />);

        expect(screen.getByText(LABEL_CURRENT)).toBeInTheDocument();
        expect(screen.getByText(LABEL_NEW)).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: BUTTON_SEND_LINK })).not.toBeInTheDocument();
        expect(requestPasswordSetupEmailMock).not.toHaveBeenCalled();
    });

    // #588 regresion: sin el campo hasPassword (undefined) se mantiene el formulario actual
    it("con hasPassword undefined muestra el formulario de cambio de contrasena", () => {
        setUser({});

        render(<ForceChangePasswordPage />);

        expect(screen.getByText(LABEL_CURRENT)).toBeInTheDocument();
        expect(screen.getByText(LABEL_NEW)).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: BUTTON_SEND_LINK })).not.toBeInTheDocument();
    });

    // Issue #757: el cambio de contrasena obligatorio es un paso sin salida; no muestra la flecha Volver.
    it("con hasPassword true no muestra el boton Volver", () => {
        setUser({ hasPassword: true });

        render(<ForceChangePasswordPage />);

        expect(screen.queryByRole("button", { name: "Volver" })).not.toBeInTheDocument();
    });

    // Issue #757: sin contrasena propia tampoco se muestra la flecha Volver.
    it("con hasPassword false no muestra el boton Volver", () => {
        setUser({ hasPassword: false });

        render(<ForceChangePasswordPage />);

        expect(screen.queryByRole("button", { name: "Volver" })).not.toBeInTheDocument();
    });
});
