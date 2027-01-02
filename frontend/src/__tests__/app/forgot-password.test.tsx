// Issue #670: la pagina de recuperar contrasena formatea los errores 422 con formatErrorDetail
// en lugar de pintar el detail crudo (lista de Pydantic) o romper el render.

import React from "react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";

const { forgotPasswordMock, replaceMock, pushMock } = vi.hoisted(() => ({
    forgotPasswordMock: vi.fn(),
    replaceMock: vi.fn(),
    pushMock: vi.fn(),
}));

vi.mock("next/navigation", () => ({
    useRouter: () => ({ push: pushMock, replace: replaceMock, back: vi.fn() }),
    useSearchParams: () => ({ get: () => null }),
}));

vi.mock("@/lib/api/users", () => ({
    forgotPassword: forgotPasswordMock,
}));

vi.mock("next/image", () => ({
    default: ({ alt, priority: _priority, ...props }: React.ImgHTMLAttributes<HTMLImageElement> & { priority?: boolean }) => (
        // eslint-disable-next-line @next/next/no-img-element
        <img alt={alt} {...props} />
    ),
}));

import { formatErrorDetail } from "@/lib/api";
import ForgotPasswordPage from "@/app/(auth)/forgot-password/page";

const FALLBACK_TEXT = "Ha ocurrido un error al procesar tu solicitud.";
const SUCCESS_TITLE = "Enlace Enviado";
const TEST_EMAIL = "a@b";

// Rechazo con la forma que produce el cliente HTTP ante una respuesta de error del backend.
function httpError(status: number, detail?: unknown) {
    return { response: { status, data: detail === undefined ? {} : { detail } } };
}

function submitWithEmail(container: HTMLElement) {
    const input = container.querySelector("input#email") as HTMLInputElement;
    fireEvent.change(input, { target: { value: TEST_EMAIL } });
    // fireEvent.submit evita la validacion nativa del navegador (type="email" con "a@b").
    fireEvent.submit(container.querySelector("form") as HTMLFormElement);
}

describe("ForgotPasswordPage: errores y exito del envio (#670)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    // Issue #670: el detail 422 de Pydantic es una lista de objetos; la pagina debe mostrar el texto
    // que devuelve formatErrorDetail en lugar de pasar el array a React.
    it("422 con detail de lista Pydantic muestra el texto de formatErrorDetail sin romper la pantalla", async () => {
        const detail = [
            {
                type: "value_error",
                loc: ["body", "email"],
                msg: "value is not a valid email address: The part after the @-sign is not valid.",
            },
        ];
        forgotPasswordMock.mockRejectedValueOnce(httpError(422, detail));

        const { container } = render(<ForgotPasswordPage />);
        submitWithEmail(container);

        // Texto esperado: campo "email" + mensaje traducido al espanol (formatErrorDetail, sin mock).
        const expected = formatErrorDetail(detail);
        expect(expected).toBe("email: Correo electrónico no válido");

        expect(await screen.findByText(expected)).toBeInTheDocument();
        expect(screen.queryByText(FALLBACK_TEXT)).not.toBeInTheDocument();
        expect(container.textContent).not.toContain("[object Object]");
    });

    // Issue #670: un detail en cadena se muestra tal cual.
    it("detail en cadena muestra esa cadena", async () => {
        const detail = "Demasiados intentos. Espera unos minutos.";
        forgotPasswordMock.mockRejectedValueOnce(httpError(429, detail));

        const { container } = render(<ForgotPasswordPage />);
        submitWithEmail(container);

        expect(await screen.findByText(detail)).toBeInTheDocument();
    });

    // Issue #670: sin detail se usa el mensaje generico de la pagina.
    it("error sin detail muestra el mensaje generico", async () => {
        forgotPasswordMock.mockRejectedValueOnce(httpError(500));

        const { container } = render(<ForgotPasswordPage />);
        submitWithEmail(container);

        expect(await screen.findByText(FALLBACK_TEXT)).toBeInTheDocument();
    });

    // Issue #670: el exito muestra la confirmacion de envio.
    it("envio correcto muestra Enlace Enviado", async () => {
        forgotPasswordMock.mockResolvedValueOnce({ message: "ok" });

        const { container } = render(<ForgotPasswordPage />);
        submitWithEmail(container);

        expect(await screen.findByText(SUCCESS_TITLE)).toBeInTheDocument();
        await waitFor(() => expect(forgotPasswordMock).toHaveBeenCalledWith(TEST_EMAIL));
    });

    // Issue #757: la pagina de recuperar contrasena muestra la flecha Volver; sin historial propio va a /login.
    describe("flecha Volver (#757)", () => {
        beforeEach(() => {
            Object.defineProperty(window.history, "length", { value: 1, configurable: true });
        });

        afterEach(() => {
            delete (window.history as unknown as { length?: number }).length;
        });

        // Issue #757: la flecha Volver esta presente y sin historial propio lleva a /login
        it("muestra la flecha Volver y sin historial propio llama a router.replace con /login", () => {
            render(<ForgotPasswordPage />);

            const volver = screen.getByRole("button", { name: "Volver" });
            fireEvent.click(volver);

            expect(replaceMock).toHaveBeenCalledWith("/login");
        });

        // Issue #757: el texto "Volver a iniciar sesión" del pie es un enlace a /login, sin icono svg
        it('"Volver a iniciar sesión" es un enlace a /login sin icono svg', () => {
            render(<ForgotPasswordPage />);

            const enlace = screen.getByRole("link", { name: "Volver a iniciar sesión" });
            expect(enlace).toHaveAttribute("href", "/login");
            expect(enlace.querySelector("svg")).toBeNull();
        });
    });
});
