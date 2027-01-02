import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";

const { registerMock, googleSignInUrlMock, pushMock, replaceMock, searchState } = vi.hoisted(() => ({
  registerMock: vi.fn(),
  googleSignInUrlMock: vi.fn(),
  pushMock: vi.fn(),
  replaceMock: vi.fn(),
  searchState: { next: null as string | null },
}));

vi.mock("@/lib/api/v2/auth", () => ({
  registerV2: registerMock,
  googleSignInUrl: googleSignInUrlMock,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock, replace: replaceMock, back: vi.fn() }),
  useSearchParams: () => ({
    get: (key: string) => (key === "next" ? searchState.next : null),
  }),
}));

vi.mock("next/image", () => ({
  default: ({ alt, priority: _priority, ...props }: React.ImgHTMLAttributes<HTMLImageElement> & { priority?: boolean }) => (
    // eslint-disable-next-line @next/next/no-img-element
    <img alt={alt} {...props} />
  ),
}));

import RegisterPage from "@/app/(auth)/register/page";

function fillForm(overrides: { password?: string; accept?: boolean } = {}) {
  fireEvent.change(screen.getByLabelText("Nombre"), { target: { value: "Ana" } });
  fireEvent.change(screen.getByLabelText("Apellido"), { target: { value: "Pérez" } });
  fireEvent.change(screen.getByLabelText("Correo electrónico"),{ target: { value: "ana@escuela.es" } });
  fireEvent.change(screen.getByLabelText("Contraseña"), {
    target: { value: overrides.password ?? crypto.randomUUID() },
  });
  if (overrides.accept !== false) {
    fireEvent.click(screen.getByLabelText(/acepto los/i));
  }
}

// R-ACC-80: alta con verificacion de correo (registro con correo y contrasena, o con Google)
describe("RegisterPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    searchState.next = null;
    googleSignInUrlMock.mockReturnValue("/api/v2/auth/google/start");
  });

  // R-AUTH-REG-01: sin casilla de terminos o con contrasena menor de 8 no se registra
  it("no llama a registerV2 si no se acepta la casilla de terminos y muestra error", async () => {
    render(<RegisterPage />);

    fillForm({ accept: false });
    fireEvent.click(screen.getByRole("button", { name: "Crear cuenta" }));

    expect(registerMock).not.toHaveBeenCalled();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  // R-AUTH-REG-02: la contrasena debe tener al menos 8 caracteres
  it("no llama a registerV2 si la contrasena tiene menos de 8 caracteres y muestra error", async () => {
    render(<RegisterPage />);

    fillForm({ password: crypto.randomUUID().slice(0, 5) });
    fireEvent.click(screen.getByRole("button", { name: "Crear cuenta" }));

    expect(registerMock).not.toHaveBeenCalled();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  // R-AUTH-REG-03 / R-ACC-11: envio valido registra la cuenta y pide revisar el correo
  it("envia el registro con los datos del formulario y muestra 'Revisa tu correo'", async () => {
    const password = crypto.randomUUID();
    registerMock.mockResolvedValueOnce({ message: "ok" });

    render(<RegisterPage />);

    fillForm({ password });
    fireEvent.click(screen.getByRole("button", { name: "Crear cuenta" }));

    await waitFor(() => {
      expect(registerMock).toHaveBeenCalledWith({
        email: "ana@escuela.es",
        password,
        first_name: "Ana",
        last_name: "Pérez",
      });
    });
    expect(await screen.findByText(/Revisa tu correo/)).toBeInTheDocument();
  });

  // R-AUTH-REG-04 / R-ACC-84: la respuesta no revela si el correo ya existe (409 muestra el mismo mensaje neutro)
  it("muestra 'Revisa tu correo' aunque registerV2 rechace con 409", async () => {
    registerMock.mockRejectedValueOnce({ response: { status: 409 } });

    render(<RegisterPage />);

    fillForm();
    fireEvent.click(screen.getByRole("button", { name: "Crear cuenta" }));

    expect(await screen.findByText(/Revisa tu correo/)).toBeInTheDocument();
  });

  // R-AUTH-REG-05: 429 indica limite de intentos
  it("muestra 'Demasiados intentos' cuando registerV2 responde 429", async () => {
    registerMock.mockRejectedValueOnce({ response: { status: 429 } });

    render(<RegisterPage />);

    fillForm();
    fireEvent.click(screen.getByRole("button", { name: "Crear cuenta" }));

    expect(await screen.findByText(/Demasiados intentos/)).toBeInTheDocument();
  });

  // R-ACC-92: el rechazo de dominio desechable llega como 422 con detail y se muestra como alerta
  it("ante 422 muestra el detail del backend como alerta y no el panel 'Revisa tu correo'", async () => {
    registerMock.mockRejectedValueOnce({
      response: { status: 422, data: { detail: "Usa un correo de un proveedor permanente" } },
    });

    render(<RegisterPage />);

    fillForm();
    fireEvent.click(screen.getByRole("button", { name: "Crear cuenta" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Usa un correo de un proveedor permanente");
    expect(screen.queryByText(/Revisa tu correo/)).not.toBeInTheDocument();
  });

  // R-ACC-92: un 422 sin detail de texto usa el aviso generico de revisar el formulario
  it("ante 422 sin detail de texto muestra 'Revisa los datos del formulario' como alerta", async () => {
    registerMock.mockRejectedValueOnce({ response: { status: 422, data: { detail: [{ msg: "invalido" }] } } });

    render(<RegisterPage />);

    fillForm();
    fireEvent.click(screen.getByRole("button", { name: "Crear cuenta" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Revisa los datos del formulario");
    expect(screen.queryByText(/Revisa tu correo/)).not.toBeInTheDocument();
  });

  // R-ACC-91: error de servidor o sin respuesta indica que el servicio no esta disponible
  it("ante 503 muestra 'El servicio no está disponible' como alerta y no el panel 'Revisa tu correo'", async () => {
    registerMock.mockRejectedValueOnce({ response: { status: 503 } });

    render(<RegisterPage />);

    fillForm();
    fireEvent.click(screen.getByRole("button", { name: "Crear cuenta" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("El servicio no está disponible. Inténtalo más tarde");
    expect(screen.queryByText(/Revisa tu correo/)).not.toBeInTheDocument();
  });

  // R-ACC-91: sin respuesta del servidor (red caida) se trata como servicio no disponible
  it("sin respuesta del servidor muestra 'El servicio no está disponible' como alerta", async () => {
    registerMock.mockRejectedValueOnce(new Error("Network Error"));

    render(<RegisterPage />);

    fillForm();
    fireEvent.click(screen.getByRole("button", { name: "Crear cuenta" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("El servicio no está disponible. Inténtalo más tarde");
    expect(screen.queryByText(/Revisa tu correo/)).not.toBeInTheDocument();
  });

  // R-AUTH-REG-06: enlaces legales y de inicio de sesion presentes
  it("muestra enlaces a terminos, privacidad e inicio de sesion", () => {
    render(<RegisterPage />);

    expect(document.querySelector('a[href="/terminos"]')).not.toBeNull();
    expect(document.querySelector('a[href="/privacidad"]')).not.toBeNull();
    expect(document.querySelector('a[href="/login"]')).not.toBeNull();
    expect(screen.getByText("Inicia sesión")).toBeInTheDocument();
  });

  // R-AUTH-REG-07: alta con Google conserva el destino de retorno (next)
  it("el boton Continuar con Google usa googleSignInUrl con el parametro next", () => {
    const next = "/invitations/accept?token=abc";
    searchState.next = next;

    render(<RegisterPage />);

    fireEvent.click(screen.getByRole("button", { name: "Continuar con Google" }));

    expect(googleSignInUrlMock).toHaveBeenCalledWith(next);
  });

  // Issue #320: el boton de Google muestra la G a la izquierda del texto (icono decorativo)
  it("el boton Continuar con Google contiene el icono de Google", () => {
    render(<RegisterPage />);

    const boton = screen.getByRole("button", { name: "Continuar con Google" });
    expect(within(boton).getByTestId("google-icon")).toBeInTheDocument();
  });

  // Issue #352: mostrar u ocultar la contrasena en el formulario de registro
  it("permite mostrar y ocultar la contrasena sin enviar el formulario", () => {
    const secret = crypto.randomUUID();
    render(<RegisterPage />);

    const passwordInput = screen.getByLabelText("Contraseña");
    expect(passwordInput).toHaveAttribute("type", "password");

    fireEvent.change(passwordInput, { target: { value: secret } });

    const showButton = screen.getByRole("button", { name: "Mostrar contraseña" });
    expect(showButton).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(showButton);

    expect(passwordInput).toHaveAttribute("type", "text");
    expect(passwordInput).toHaveValue(secret);
    expect(registerMock).not.toHaveBeenCalled();

    const hideButton = screen.getByRole("button", { name: "Ocultar contraseña" });
    expect(hideButton).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(hideButton);

    expect(passwordInput).toHaveAttribute("type", "password");
    expect(passwordInput).toHaveValue(secret);
    expect(screen.getByRole("button", { name: "Mostrar contraseña" })).toHaveAttribute("aria-pressed", "false");
  });

  // R-AUTH-REG-07: el enlace a login conserva el destino de retorno (next)
  it("el enlace a login incluye el parametro next", () => {
    const next = "/invitations/accept?token=abc";
    searchState.next = next;

    render(<RegisterPage />);

    const loginLink = document.querySelector('a[href^="/login"]');
    expect(loginLink).not.toBeNull();
    expect(loginLink?.getAttribute("href")).toContain(encodeURIComponent(next));
  });

  // R-AUTH-REG-07 / R-ACC-80: un next con barra invertida se descarta (igual que _safe_next del backend)
  it("con next que contiene barra invertida, el enlace a login no lleva next y Google se llama sin next", () => {
    searchState.next = "/\\evil.com";

    render(<RegisterPage />);

    const loginLink = document.querySelector('a[href^="/login"]');
    expect(loginLink?.getAttribute("href")).toBe("/login");

    fireEvent.click(screen.getByRole("button", { name: "Continuar con Google" }));
    expect(googleSignInUrlMock).toHaveBeenCalledWith(undefined);
  });

  // Issue #757: sin historial propio (history.length = 1) la flecha Volver sustituye por /login
  describe("flecha Volver (#757)", () => {
    beforeEach(() => {
      // Fija un historial de una sola entrada para que la flecha use el fallback.
      Object.defineProperty(window.history, "length", { value: 1, configurable: true });
    });

    afterEach(() => {
      delete (window.history as unknown as { length?: number }).length;
    });

    // Issue #757: la pantalla de registro muestra la flecha Volver
    it("muestra la flecha Volver", () => {
      render(<RegisterPage />);

      expect(screen.getByRole("button", { name: "Volver" })).toBeInTheDocument();
    });

    // Issue #757: sin next, la flecha Volver sustituye la entrada por /login
    it("sin next, la flecha Volver llama a router.replace con /login", () => {
      render(<RegisterPage />);

      fireEvent.click(screen.getByRole("button", { name: "Volver" }));

      expect(replaceMock).toHaveBeenCalledWith("/login");
      expect(pushMock).not.toHaveBeenCalled();
    });

    // Issue #757: con next la flecha Volver conserva el destino de retorno en /login
    it("con next, la flecha Volver usa /login?next= con el valor codificado", () => {
      const next = "/invitations/accept?token=abc";
      searchState.next = next;

      render(<RegisterPage />);

      fireEvent.click(screen.getByRole("button", { name: "Volver" }));

      expect(replaceMock).toHaveBeenCalledWith(`/login?next=${encodeURIComponent(next)}`);
    });

    // Issue #757: el panel "Revisa tu correo" tambien muestra la flecha Volver
    it("muestra la flecha Volver en el panel 'Revisa tu correo'", async () => {
      registerMock.mockResolvedValueOnce({ message: "ok" });

      render(<RegisterPage />);

      fillForm();
      fireEvent.click(screen.getByRole("button", { name: "Crear cuenta" }));

      expect(await screen.findByText(/Revisa tu correo/)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Volver" })).toBeInTheDocument();
    });
  });
});
