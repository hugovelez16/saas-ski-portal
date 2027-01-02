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
import { LEGAL_LINKS } from "@/lib/legal-config";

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
    });
  });

  // #650: el paso de credenciales no muestra acceso por solicitud, pie de texto duplicado ni enlaces legales repetidos.
  describe("paso de credenciales (#650)", () => {
    it("no muestra el texto ni el boton Solicitar acceso", () => {
      render(<LoginPage />);

      expect(screen.queryByText("Solicitar acceso")).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Solicitar acceso" })).not.toBeInTheDocument();
    });

    it('no muestra el texto "Consulta los"', () => {
      render(<LoginPage />);

      expect(screen.queryByText(/Consulta los/)).not.toBeInTheDocument();
    });

    it('no muestra "Vesotel Jornadas © 2026" y sigue mostrando el titulo "Vesotel Jornadas"', () => {
      render(<LoginPage />);

      expect(screen.queryByText("Vesotel Jornadas © 2026")).not.toBeInTheDocument();
      expect(screen.getByText("Vesotel Jornadas")).toBeInTheDocument();
    });

    it('muestra el enlace "Crear cuenta" exactamente una vez', () => {
      render(<LoginPage />);

      expect(screen.getAllByRole("link", { name: "Crear cuenta" })).toHaveLength(1);
    });

    // Etiquetas y destinos reales tomados de LEGAL_LINKS (frontend/src/lib/legal-config.ts)
    it.each([...LEGAL_LINKS])('el enlace legal "$label" aparece una vez y apunta a $href', ({ label, href }) => {
      render(<LoginPage />);

      const enlaces = screen.getAllByRole("link", { name: label });
      expect(enlaces).toHaveLength(1);
      expect(enlaces[0]).toHaveAttribute("href", href);
    });

    it("no hay enlaces extra a /terminos ni a /privacidad", () => {
      render(<LoginPage />);

      for (const destino of ["/terminos", "/privacidad"]) {
        const enlaces = screen.getAllByRole("link").filter((enlace) => enlace.getAttribute("href") === destino);
        expect(enlaces).toHaveLength(1);
      }
    });

    it('el boton "Continuar con Google" va antes en el DOM que el campo de correo', () => {
      render(<LoginPage />);

      const google = screen.getByRole("button", { name: "Continuar con Google" });
      const correo = screen.getByLabelText("Correo electrónico");
      expect(google.compareDocumentPosition(correo) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    });

    it('muestra el texto "o con tu correo"', () => {
      render(<LoginPage />);

      expect(screen.getByText("o con tu correo")).toBeInTheDocument();
    });

    it('"Crear cuenta" va despues en el DOM del boton de enviar (type submit)', () => {
      render(<LoginPage />);

      const enviar = screen.getByRole("button", { name: "Iniciar sesión" });
      const crear = screen.getByRole("link", { name: "Crear cuenta" });
      expect(enviar).toHaveAttribute("type", "submit");
      expect(enviar.compareDocumentPosition(crear) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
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

    // Issue #757: en el paso 2FA no hay boton Volver exacto; solo "Volver a iniciar sesión"
    it('en el paso 2FA no muestra un boton "Volver" exacto', async () => {
      render(<LoginPage />);

      await entrarEnPasoDeCodigo();

      expect(screen.queryByRole("button", { name: "Volver" })).not.toBeInTheDocument();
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

  // Issue #757: la pantalla de inicio de sesion es raiz del flujo de autenticacion; no lleva flecha Volver.
  describe("sin flecha Volver (#757)", () => {
    // Issue #757: en el paso de credenciales no hay boton Volver (el enlace de inicio es un link aparte)
    it('en el paso de credenciales no muestra un boton "Volver"', () => {
      render(<LoginPage />);

      expect(screen.queryByRole("button", { name: "Volver" })).not.toBeInTheDocument();
    });
  });

  // #673: un bypass automatico de desarrollo fallido no muestra error; el formulario sigue usable
  describe("bypass automatico de desarrollo", () => {
    beforeEach(() => {
      global.fetch = vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ dev_bypass: true, email: "dev@vesotel.com" }),
      }) as unknown as typeof fetch;
    });

    it("si devLogin automatico falla se llama con silent, no hay error y el boton queda habilitado", async () => {
      devLoginMock.mockRejectedValueOnce({ response: { status: 401 } });

      render(<LoginPage />);

      await waitFor(() => {
        expect(devLoginMock).toHaveBeenCalledWith({ silent: true });
      });

      await waitFor(() => {
        expect(screen.getByRole("button", { name: "Entrar como administrador (desarrollo)" })).toBeEnabled();
      });
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
      expect(
        screen.queryByText("Credenciales inválidas, código incorrecto o error de conexión")
      ).not.toBeInTheDocument();
    });
  });
});
