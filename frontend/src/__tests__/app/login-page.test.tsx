import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";

const { loginMock, devLoginMock, verify2FAMock, pushMock, resendVerificationMock, googleSignInUrlMock } = vi.hoisted(() => ({
  loginMock: vi.fn(),
  devLoginMock: vi.fn(),
  verify2FAMock: vi.fn(),
  pushMock: vi.fn(),
  resendVerificationMock: vi.fn(),
  googleSignInUrlMock: vi.fn(),
}));

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({
    login: loginMock,
    devLogin: devLoginMock,
    verify2FA: verify2FAMock,
  }),
}));

vi.mock("@/lib/api/v2/auth", () => ({
  resendVerificationV2: resendVerificationMock,
  googleSignInUrl: googleSignInUrlMock,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

vi.mock("@/lib/config", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/config")>()),
  CONTACT_EMAIL: "contacto@vesotel.com",
}));

vi.mock("next/image", () => ({
  default: ({ alt, priority: _priority, ...props }: React.ImgHTMLAttributes<HTMLImageElement> & { priority?: boolean }) => (
    // eslint-disable-next-line @next/next/no-img-element
    <img alt={alt} {...props} />
  ),
}));

import LoginPage from "@/app/(auth)/login/page";

// R-ACC-80: inicio de sesion con cuenta verificada, sin verificar o con Google
describe("LoginPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ dev_bypass: false }),
    }) as unknown as typeof fetch;
  });

  it("muestra el mensaje de cuenta suspendida cuando el backend responde 403 (R-ACC-10)", async () => {
    loginMock.mockRejectedValueOnce({ response: { status: 403 } });

    render(<LoginPage />);

    fireEvent.change(screen.getByLabelText("Correo electrónico"), { target: { value: "suspendido@vesotel.com" } });
    fireEvent.change(screen.getByLabelText("Contraseña"), { target: { value: "secreta123" } });
    fireEvent.click(screen.getByRole("button", { name: "Iniciar sesión" }));

    await waitFor(() => {
      expect(global.fetch).toHaveBeenCalledWith("/api/v2/auth/dev-status");
      expect(
        screen.getByText("Tu cuenta ha sido suspendida. Contacta con soporte")
      ).toBeInTheDocument();
    });
  });

  it("muestra el mensaje generico cuando el backend responde 401", async () => {
    loginMock.mockRejectedValueOnce({ response: { status: 401 } });

    render(<LoginPage />);

    fireEvent.change(screen.getByLabelText("Correo electrónico"), { target: { value: "mal@vesotel.com" } });
    fireEvent.change(screen.getByLabelText("Contraseña"), { target: { value: "incorrecta" } });
    fireEvent.click(screen.getByRole("button", { name: "Iniciar sesión" }));

    await waitFor(() => {
      expect(
        screen.getByText("Credenciales inválidas, código incorrecto o error de conexión")
      ).toBeInTheDocument();
    });
  });

  // R-AUTH-LOG-01: enlace de registro
  it("muestra el enlace Crear cuenta que lleva a /register", () => {
    render(<LoginPage />);

    expect(screen.getByRole("link", { name: "Crear cuenta" })).toHaveAttribute("href", "/register");
  });

  // R-AUTH-LOG-02 / R-ACC-83: 403 por correo no verificado ofrece reenviar el correo de verificacion
  it("ante 403 por correo no verificado muestra aviso y reenvia el correo de verificacion", async () => {
    const email = "pendiente@vesotel.com";
    loginMock.mockRejectedValueOnce({
      response: {
        status: 403,
        data: { detail: "Debes verificar tu correo electronico antes de iniciar sesion" },
      },
    });
    resendVerificationMock.mockResolvedValueOnce({ message: "ok" });

    render(<LoginPage />);

    fireEvent.change(screen.getByLabelText("Correo electrónico"), { target: { value: email } });
    fireEvent.change(screen.getByLabelText("Contraseña"), { target: { value: crypto.randomUUID() } });
    fireEvent.click(screen.getByRole("button", { name: "Iniciar sesión" }));

    expect(await screen.findByText("Tu cuenta aún no está verificada")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reenviar correo de verificación" }));

    await waitFor(() => {
      expect(resendVerificationMock).toHaveBeenCalledWith(email);
    });
    expect(await screen.findByText(/Si el correo/)).toBeInTheDocument();
  });

  // R-AUTH-LOG-02: un 403 con otro detalle sigue siendo cuenta suspendida
  it("ante 403 con otro detalle muestra el mensaje de cuenta suspendida", async () => {
    loginMock.mockRejectedValueOnce({
      response: { status: 403, data: { detail: "Cuenta desactivada" } },
    });

    render(<LoginPage />);

    fireEvent.change(screen.getByLabelText("Correo electrónico"), { target: { value: "suspendido@vesotel.com" } });
    fireEvent.change(screen.getByLabelText("Contraseña"), { target: { value: crypto.randomUUID() } });
    fireEvent.click(screen.getByRole("button", { name: "Iniciar sesión" }));

    expect(await screen.findByText("Tu cuenta ha sido suspendida. Contacta con soporte")).toBeInTheDocument();
    expect(screen.queryByText("Tu cuenta aún no está verificada")).not.toBeInTheDocument();
  });

  // R-AUTH-GOO-01: boton de acceso con Google presente
  it("muestra el boton Continuar con Google", () => {
    render(<LoginPage />);

    expect(screen.getByRole("button", { name: "Continuar con Google" })).toBeInTheDocument();
  });

  // Issue #320: el boton de Google muestra la G a la izquierda del texto (icono decorativo)
  it("el boton Continuar con Google contiene el icono de Google", () => {
    render(<LoginPage />);

    const boton = screen.getByRole("button", { name: "Continuar con Google" });
    expect(within(boton).getByTestId("google-icon")).toBeInTheDocument();
  });

  // Issue #352: mostrar u ocultar la contrasena en el formulario de login
  it("permite mostrar y ocultar la contrasena sin enviar el formulario", () => {
    const secret = crypto.randomUUID();
    render(<LoginPage />);

    const passwordInput = screen.getByLabelText("Contraseña");
    expect(passwordInput).toHaveAttribute("type", "password");

    fireEvent.change(passwordInput, { target: { value: secret } });

    const showButton = screen.getByRole("button", { name: "Mostrar contraseña" });
    expect(showButton).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(showButton);

    expect(passwordInput).toHaveAttribute("type", "text");
    expect(passwordInput).toHaveValue(secret);
    expect(loginMock).not.toHaveBeenCalled();

    const hideButton = screen.getByRole("button", { name: "Ocultar contraseña" });
    expect(hideButton).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(hideButton);

    expect(passwordInput).toHaveAttribute("type", "password");
    expect(passwordInput).toHaveValue(secret);
    expect(screen.getByRole("button", { name: "Mostrar contraseña" })).toHaveAttribute("aria-pressed", "false");
  });

  describe("parametros de retorno de Google", () => {
    const originalUrl = window.location.pathname + window.location.search;

    afterEach(() => {
      window.history.pushState({}, "", originalUrl);
    });

    // R-AUTH-GOO-02 / R-ACC-96: cuenta de Google no verificada
    it("con google_error=account_unverified muestra cuenta no verificada", async () => {
      window.history.pushState({}, "", "/login?google_error=account_unverified");

      render(<LoginPage />);

      expect(await screen.findByText("Tu cuenta aún no está verificada")).toBeInTheDocument();
    });

    // R-AUTH-GOO-03 / R-ACC-96: cuenta de Google suspendida
    it("con google_error=suspended muestra el mensaje de cuenta suspendida", async () => {
      window.history.pushState({}, "", "/login?google_error=suspended");

      render(<LoginPage />);

      expect(await screen.findByText("Tu cuenta ha sido suspendida. Contacta con soporte")).toBeInTheDocument();
    });

    // R-AUTH-GOO-04 / R-ACC-96: 2FA tras login con Google pide el codigo directamente
    it("con google_2fa=1 muestra directamente el paso de codigo de 6 digitos", async () => {
      window.history.pushState({}, "", "/login?google_2fa=1");

      render(<LoginPage />);

      expect(await screen.findByText("Código de Verificación")).toBeInTheDocument();
    });
  });

  // #560: textos visibles del login en espanol (labels, enlace, boton, titulo, pie y dialogo)
  describe("textos visibles en espanol (#560)", () => {
    it("muestra los labels Correo electrónico y Contraseña", () => {
      render(<LoginPage />);

      expect(screen.getByLabelText("Correo electrónico")).toBeInTheDocument();
      expect(screen.getByLabelText("Contraseña")).toBeInTheDocument();
    });

    it("muestra el enlace ¿Olvidaste tu contraseña?", () => {
      render(<LoginPage />);

      expect(screen.getByRole("button", { name: "¿Olvidaste tu contraseña?" })).toBeInTheDocument();
    });

    it("muestra el boton Iniciar sesión y el titulo Vesotel Jornadas", () => {
      render(<LoginPage />);

      expect(screen.getByRole("button", { name: "Iniciar sesión" })).toBeInTheDocument();
      expect(screen.getByText("Vesotel Jornadas")).toBeInTheDocument();
      expect(screen.getByText("Vesotel Jornadas © 2026")).toBeInTheDocument();
    });

    it("el boton Solicitar acceso abre el dialogo con titulo, descripcion y correo de contacto", async () => {
      render(<LoginPage />);

      fireEvent.click(screen.getByRole("button", { name: "Solicitar acceso" }));

      const dialog = await screen.findByRole("dialog");
      expect(within(dialog).getByText("Solicitar acceso")).toBeInTheDocument();
      expect(
        within(dialog).getByText(/Contacta con el administrador para solicitar acceso a la plataforma\./)
      ).toBeInTheDocument();
      expect(within(dialog).getByText(/Correo: contacto@vesotel\.com/)).toBeInTheDocument();
    });
  });

  // Issue #532: volver atras desde el login. En credenciales, enlace a la pagina de inicio;
  // en el paso 2FA, boton que regresa al formulario de credenciales.
  describe("volver atras (#532)", () => {
    // Codigo de 6 digitos generado en cada prueba (nunca literal).
    const codigoAleatorio = () => crypto.randomUUID().replace(/\D/g, "").padEnd(6, "0").slice(0, 6);

    const campoOtp = (indice: number) => document.getElementById(`otp-${indice}`) as HTMLInputElement;

    async function entrarEnPasoDeCodigo() {
      loginMock.mockResolvedValueOnce({ requires2FA: true });
      fireEvent.change(screen.getByLabelText("Correo electrónico"), { target: { value: "monitor@vesotel.com" } });
      fireEvent.change(screen.getByLabelText("Contraseña"), { target: { value: crypto.randomUUID() } });
      fireEvent.click(screen.getByRole("button", { name: "Iniciar sesión" }));
      expect(await screen.findByText("Código de Verificación")).toBeInTheDocument();
    }

    // Issue #532: en el paso de credenciales el enlace lleva a la pagina de inicio.
    it('en el paso de credenciales muestra el enlace "Volver a la página de inicio" con href /', () => {
      render(<LoginPage />);

      expect(screen.getByRole("link", { name: "Volver a la página de inicio" })).toHaveAttribute("href", "/");
    });

    // Issue #532: en el paso 2FA el enlace a la pagina de inicio desaparece.
    it("en el paso 2FA no muestra el enlace a la pagina de inicio", async () => {
      render(<LoginPage />);

      await entrarEnPasoDeCodigo();

      expect(screen.queryByRole("link", { name: "Volver a la página de inicio" })).not.toBeInTheDocument();
    });

    // Issue #532: en el paso 2FA el boton regresa al formulario de credenciales sin verificar nada.
    it('en el paso 2FA "Volver a iniciar sesión" regresa al formulario de credenciales', async () => {
      render(<LoginPage />);

      await entrarEnPasoDeCodigo();
      fireEvent.click(screen.getByRole("button", { name: "Volver a iniciar sesión" }));

      expect(await screen.findByLabelText("Correo electrónico")).toBeInTheDocument();
      expect(screen.queryByText("Código de Verificación")).not.toBeInTheDocument();
      expect(verify2FAMock).not.toHaveBeenCalled();
    });

    // Issue #532: volver borra el codigo parcial: al entrar otra vez en el paso 2FA los campos estan vacios.
    it("volver borra el codigo introducido", async () => {
      render(<LoginPage />);

      await entrarEnPasoDeCodigo();
      codigoAleatorio()
        .slice(0, 3)
        .split("")
        .forEach((digito, indice) => fireEvent.change(campoOtp(indice), { target: { value: digito } }));
      fireEvent.click(screen.getByRole("button", { name: "Volver a iniciar sesión" }));

      await entrarEnPasoDeCodigo();

      expect(campoOtp(0)).toHaveValue("");
      expect(campoOtp(2)).toHaveValue("");
    });

    // Issue #532: volver borra el mensaje de error del paso 2FA.
    it("volver borra el mensaje de error del codigo", async () => {
      render(<LoginPage />);

      await entrarEnPasoDeCodigo();
      verify2FAMock.mockRejectedValueOnce({ response: { status: 401 } });
      codigoAleatorio()
        .split("")
        .forEach((digito, indice) => fireEvent.change(campoOtp(indice), { target: { value: digito } }));
      expect(await screen.findByText("Código incorrecto o expirado")).toBeInTheDocument();

      fireEvent.click(screen.getByRole("button", { name: "Volver a iniciar sesión" }));

      expect(await screen.findByLabelText("Correo electrónico")).toBeInTheDocument();
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    });
  });
});
