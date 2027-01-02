import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";

const { verifyEmailMock, resendMock, tokenState, replaceMock } = vi.hoisted(() => ({
  verifyEmailMock: vi.fn(),
  resendMock: vi.fn(),
  tokenState: { token: null as string | null },
  replaceMock: vi.fn(),
}));

vi.mock("@/lib/api/v2/auth", () => ({
  verifyEmailV2: verifyEmailMock,
  resendVerificationV2: resendMock,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: replaceMock, back: vi.fn() }),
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

import VerifyEmailPage from "@/app/(auth)/verify-email/page";

// R-ACC-80: verificacion del correo tras el alta
describe("VerifyEmailPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    tokenState.token = crypto.randomUUID();
  });

  // R-AUTH-VER-01 / R-ACC-85: token valido confirma el correo y ofrece ir a login
  it("muestra 'Correo verificado' y enlace a /login cuando el token es valido", async () => {
    verifyEmailMock.mockResolvedValueOnce({ message: "ok" });

    render(<VerifyEmailPage />);

    expect(await screen.findByText(/Correo verificado/)).toBeInTheDocument();
    expect(document.querySelector('a[href="/login"]')).not.toBeNull();
  });

  // R-AUTH-VER-02: el token se consume una sola vez con el valor de la URL
  it("llama a verifyEmailV2 una sola vez con el token de la URL", async () => {
    const token = tokenState.token;
    verifyEmailMock.mockResolvedValueOnce({ message: "ok" });

    render(<VerifyEmailPage />);

    await screen.findByText(/Correo verificado/);
    expect(verifyEmailMock).toHaveBeenCalledTimes(1);
    expect(verifyEmailMock).toHaveBeenCalledWith(token);
  });

  // R-AUTH-VER-03 / R-ACC-86 (reenvio): token caducado o ya usado muestra error y formulario de reenvio
  it("muestra error de enlace caducado y reenvia el enlace al email indicado", async () => {
    verifyEmailMock.mockRejectedValueOnce({ response: { status: 400 } });
    resendMock.mockResolvedValueOnce({ message: "ok" });

    render(<VerifyEmailPage />);

    expect(await screen.findByText(/caducado|ya se ha usado/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Correo electrónico"),{ target: { value: "pendiente@escuela.es" } });
    fireEvent.click(screen.getByRole("button", { name: "Reenviar enlace" }));

    await waitFor(() => {
      expect(resendMock).toHaveBeenCalledWith("pendiente@escuela.es");
    });
    expect(await screen.findByText(/Si el correo/)).toBeInTheDocument();
  });

  // R-AUTH-VER-04: sin token no se llama al backend y se indica enlace no valido
  it("sin token muestra enlace no valido y no llama a verifyEmailV2", () => {
    tokenState.token = null;

    render(<VerifyEmailPage />);

    expect(screen.getByText(/enlace no válido/i)).toBeInTheDocument();
    expect(verifyEmailMock).not.toHaveBeenCalled();
  });

  // Issue #757: la flecha Volver esta presente sin token y con token; sin historial propio lleva a /login.
  describe("flecha Volver (#757)", () => {
    beforeEach(() => {
      Object.defineProperty(window.history, "length", { value: 1, configurable: true });
    });

    afterEach(() => {
      delete (window.history as unknown as { length?: number }).length;
    });

    // Issue #757: sin token la pagina muestra la flecha y el fallback es /login
    it("sin token muestra la flecha Volver y sin historial propio va a /login", () => {
      tokenState.token = null;

      render(<VerifyEmailPage />);

      const volver = screen.getByRole("button", { name: "Volver" });
      fireEvent.click(volver);

      expect(replaceMock).toHaveBeenCalledWith("/login");
    });

    // Issue #757: con token la flecha Volver esta presente y el fallback es /login
    it("con token muestra la flecha Volver y sin historial propio va a /login", async () => {
      verifyEmailMock.mockResolvedValueOnce({ message: "ok" });

      render(<VerifyEmailPage />);

      await screen.findByText(/Correo verificado/);
      const volver = screen.getByRole("button", { name: "Volver" });
      fireEvent.click(volver);

      expect(replaceMock).toHaveBeenCalledWith("/login");
    });
  });

  // Issue #532: "Volver a iniciar sesion" con href /login en los estados verificando y caducado.
  describe("enlace Volver a iniciar sesión (#532)", () => {
    // R-AUTH-VER-01: mientras se verifica el correo el enlace de vuelta ya esta disponible
    it("muestra Volver a iniciar sesión con href /login mientras se verifica el correo", () => {
      verifyEmailMock.mockReturnValueOnce(new Promise(() => {}));

      render(<VerifyEmailPage />);

      expect(screen.getByText("Verificando tu correo...")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Volver a iniciar sesión" })).toHaveAttribute("href", "/login");
    });

    // R-AUTH-VER-03: con el enlace caducado tambien se ofrece volver a iniciar sesion
    it("muestra Volver a iniciar sesión con href /login cuando el enlace ha caducado", async () => {
      verifyEmailMock.mockRejectedValueOnce({ response: { status: 400 } });

      render(<VerifyEmailPage />);

      expect(await screen.findByText(/caducado|ya se ha usado/i)).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Volver a iniciar sesión" })).toHaveAttribute("href", "/login");
    });
  });
});
