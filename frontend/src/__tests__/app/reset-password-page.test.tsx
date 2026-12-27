// Issue #532: la pagina de restablecer contrasena ofrece "Volver a iniciar sesion" en el pie.

import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";

const { tokenState, resetPasswordMock } = vi.hoisted(() => ({
    tokenState: { token: null as string | null },
    resetPasswordMock: vi.fn(),
}));

vi.mock("next/navigation", () => ({
    useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
    useSearchParams: () => ({
        get: (key: string) => (key === "token" ? tokenState.token : null),
    }),
}));

vi.mock("@/lib/api/users", () => ({
    resetPassword: resetPasswordMock,
}));

vi.mock("next/image", () => ({
    default: ({ alt, priority: _priority, ...props }: React.ImgHTMLAttributes<HTMLImageElement> & { priority?: boolean }) => (
        // eslint-disable-next-line @next/next/no-img-element
        <img alt={alt} {...props} />
    ),
}));

import ResetPasswordPage from "@/app/(auth)/reset-password/page";

describe("ResetPasswordPage: enlace de pie (#532)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        tokenState.token = crypto.randomUUID();
    });

    // Issue #532: el pie ofrece volver al login con href /login.
    it('muestra el enlace "Volver a iniciar sesión" con href /login', () => {
        render(<ResetPasswordPage />);

        expect(screen.getByRole("link", { name: "Volver a iniciar sesión" })).toHaveAttribute("href", "/login");
    });

    // Issue #532: el enlace convive con el formulario de nueva contrasena.
    it("el enlace de pie se muestra junto al formulario de nueva contrasena", () => {
        render(<ResetPasswordPage />);

        expect(screen.getByRole("button", { name: "Restablecer Contraseña" })).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Volver a iniciar sesión" })).toBeInTheDocument();
    });
});
