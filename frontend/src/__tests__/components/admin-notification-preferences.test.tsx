import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, cleanup } from "@testing-library/react";

// Issue #468, contrato Frontend: avisos de plataforma del administrador.
// Cliente `lib/api/admin-notification-preferences` (GET/PUT /v2/admin/notification-preferences/me)
// y componente AdminNotificationPreferences. Se mockea solo la capa HTTP (`@/lib/api`) para
// comprobar el payload snake_case exacto que llega al backend.

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
  put: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  default: apiMock,
  describeLoadError: (_error: unknown, fallback: string) => fallback,
}));

// Issue #447: el modo "ver como" llega como user.isReadOnlyView; la suplantacion como user.isImpersonated.
const authMock = vi.hoisted(() => ({
  user: null as Record<string, unknown> | null,
}));

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: authMock.user }),
}));

import { AdminNotificationPreferences } from "@/components/push/admin-notification-preferences";
import {
  getAdminNotificationPreferences,
  saveAdminNotificationPreferences,
} from "@/lib/api/admin-notification-preferences";

const RUTA = "/v2/admin/notification-preferences/me";
const SILENCIO = { meta: { silent: true } };

type Wire = {
  push_enabled: boolean;
  push_support_reports: boolean;
  push_registrations: boolean;
  push_operational_alerts: boolean;
  email_support_reports: boolean;
  email_operational_alerts: boolean;
  quiet_hours: { start: string; end: string; timezone: string } | null;
  consent_at: string | null;
  consent_revoked_at: string | null;
};

function makeWire(overrides: Partial<Wire> = {}): Wire {
  return {
    push_enabled: true,
    push_support_reports: true,
    push_registrations: true,
    push_operational_alerts: true,
    email_support_reports: true,
    email_operational_alerts: true,
    quiet_hours: null,
    consent_at: null,
    consent_revoked_at: null,
    ...overrides,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  authMock.user = { id: crypto.randomUUID(), role: "admin", activeRole: "admin", isImpersonated: false, isReadOnlyView: false };
  apiMock.get.mockResolvedValue({ data: makeWire() });
  apiMock.put.mockImplementation(async () => ({ data: makeWire() }));
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("admin-notification-preferences: cliente", () => {
  it("GET devuelve las preferencias en camelCase, incluidas las horas de silencio y el consentimiento", async () => {
    // Issue #468, contrato Frontend: el backend responde en snake_case, el cliente expone camelCase
    apiMock.get.mockResolvedValue({
      data: makeWire({
        push_registrations: false,
        email_operational_alerts: false,
        quiet_hours: { start: "22:00", end: "08:00", timezone: "Europe/Madrid" },
        consent_at: "2026-12-01T10:00:00Z",
      }),
    });

    const prefs = await getAdminNotificationPreferences();

    expect(apiMock.get).toHaveBeenCalledWith(RUTA, SILENCIO);
    expect(prefs).toEqual({
      pushEnabled: true,
      pushSupportReports: true,
      pushRegistrations: false,
      pushOperationalAlerts: true,
      emailSupportReports: true,
      emailOperationalAlerts: false,
      quietHours: { start: "22:00", end: "08:00", timezone: "Europe/Madrid" },
      consentAt: "2026-12-01T10:00:00Z",
      consentRevokedAt: null,
    });
  });

  it("PUT envia solo los siete campos en snake_case, sin campos de consentimiento", async () => {
    // Issue #468, contrato Frontend: el backend prohibe campos extra; consent_* lo fija el servidor
    apiMock.put.mockResolvedValue({ data: makeWire({ push_enabled: false }) });

    const guardadas = await saveAdminNotificationPreferences({
      pushEnabled: false,
      pushSupportReports: true,
      pushRegistrations: true,
      pushOperationalAlerts: true,
      emailSupportReports: false,
      emailOperationalAlerts: true,
      quietHours: null,
    });

    expect(apiMock.put).toHaveBeenCalledWith(
      RUTA,
      {
        push_enabled: false,
        push_support_reports: true,
        push_registrations: true,
        push_operational_alerts: true,
        email_support_reports: false,
        email_operational_alerts: true,
        quiet_hours: null,
      },
      SILENCIO,
    );
    expect(guardadas.pushEnabled).toBe(false);
  });
});

describe("admin-notification-preferences: AdminNotificationPreferences", () => {
  it("con rol admin renderiza la tarjeta Avisos de plataforma y carga las preferencias", async () => {
    // Issue #468, contrato Frontend: visible solo para administradores
    render(<AdminNotificationPreferences />);

    expect(await screen.findByText("Avisos de plataforma")).toBeInTheDocument();
    expect(await screen.findByRole("switch", { name: "Recibir notificaciones push" })).toBeChecked();
    expect(apiMock.get).toHaveBeenCalledWith(RUTA, SILENCIO);
  });

  it("con rol distinto de admin no renderiza nada y no pide datos", async () => {
    // Issue #468, contrato Frontend: no admin no ve el bloque
    authMock.user = { id: crypto.randomUUID(), role: "manager", activeRole: "manager", isImpersonated: false, isReadOnlyView: false };

    const { container } = render(<AdminNotificationPreferences />);

    expect(container).toBeEmptyDOMElement();
    expect(apiMock.get).not.toHaveBeenCalled();
  });

  it("con usuario suplantado no renderiza nada aunque el rol sea admin", async () => {
    // Issue #468, contrato Frontend: la suplantacion no edita preferencias de plataforma
    authMock.user = { id: crypto.randomUUID(), role: "admin", activeRole: "admin", isImpersonated: true, isReadOnlyView: false };

    const { container } = render(<AdminNotificationPreferences />);

    expect(container).toBeEmptyDOMElement();
    expect(apiMock.get).not.toHaveBeenCalled();
  });

  it("en modo ver como muestra el aviso de solo lectura sin pedir datos ni boton de guardar", async () => {
    // Issue #447 / #468, R-ACC-47: el backend responde 403 en modo ver como; no se llama al GET ni se ofrece guardar
    authMock.user = { id: crypto.randomUUID(), role: "admin", activeRole: "admin", isImpersonated: false, isReadOnlyView: true };

    render(<AdminNotificationPreferences />);

    expect(screen.getByText("Avisos de plataforma")).toBeInTheDocument();
    expect(screen.getByText(/ver como/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Guardar preferencias" })).toBeNull();
    expect(apiMock.get).not.toHaveBeenCalled();
  });

  it("deshabilita las categorias push cuando el interruptor general esta apagado y no los de correo", async () => {
    // Issue #468, contrato Frontend: el general corta las categorias push; el correo sigue activo
    apiMock.get.mockResolvedValue({ data: makeWire({ push_enabled: false }) });

    render(<AdminNotificationPreferences />);

    expect(await screen.findByRole("switch", { name: "Reportes de soporte" })).toBeDisabled();
    expect(screen.getByRole("switch", { name: "Registros" })).toBeDisabled();
    expect(screen.getByRole("switch", { name: "Alertas operativas" })).toBeDisabled();
    expect(screen.getByRole("switch", { name: "Correo de soporte" })).toBeEnabled();
    expect(screen.getByRole("switch", { name: "Correo de alertas operativas" })).toBeEnabled();
  });

  it("guardar envia el payload snake_case exacto y muestra el estado de exito", async () => {
    // Issue #468, contrato Frontend: PUT con los siete campos; confirmacion en role="status"
    render(<AdminNotificationPreferences />);

    fireEvent.click(await screen.findByRole("switch", { name: "Registros" }));
    fireEvent.click(screen.getByRole("switch", { name: "Correo de soporte" }));
    fireEvent.click(screen.getByRole("button", { name: "Guardar preferencias" }));

    await waitFor(() => expect(apiMock.put).toHaveBeenCalledTimes(1));
    expect(apiMock.put).toHaveBeenCalledWith(
      RUTA,
      {
        push_enabled: true,
        push_support_reports: true,
        push_registrations: false,
        push_operational_alerts: true,
        email_support_reports: false,
        email_operational_alerts: true,
        quiet_hours: null,
      },
      SILENCIO,
    );
    expect(await screen.findByRole("status")).toHaveTextContent("Preferencias guardadas.");
  });

  it("con inicio de silencio sin fin muestra el aviso de validacion y no llama al PUT", async () => {
    // Issue #468, contrato Frontend: misma validacion que PushPreferences
    render(<AdminNotificationPreferences />);

    fireEvent.change(await screen.findByLabelText("Inicio de silencio"), { target: { value: "22:00" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar preferencias" }));

    expect(screen.getByRole("alert")).toHaveTextContent("Indica el inicio y el fin de silencio, o deja ambos vacíos.");
    expect(apiMock.put).not.toHaveBeenCalled();
  });

  it("con inicio y fin iguales muestra el aviso de validacion y no llama al PUT", async () => {
    // Issue #468, contrato Frontend: horas iguales no son una ventana valida
    render(<AdminNotificationPreferences />);

    fireEvent.change(await screen.findByLabelText("Inicio de silencio"), { target: { value: "22:00" } });
    fireEvent.change(screen.getByLabelText("Fin de silencio"), { target: { value: "22:00" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar preferencias" }));

    expect(screen.getByRole("alert")).toHaveTextContent("no pueden coincidir");
    expect(apiMock.put).not.toHaveBeenCalled();
  });

  it("con horas de silencio validas envia quiet_hours con la zona elegida y por defecto Europe/Madrid", async () => {
    // Issue #468, contrato Frontend: zona por defecto Europe/Madrid; quiet_hours en snake_case
    render(<AdminNotificationPreferences />);

    expect(await screen.findByLabelText("Zona horaria")).toHaveValue("Europe/Madrid");
    fireEvent.change(screen.getByLabelText("Inicio de silencio"), { target: { value: "22:00" } });
    fireEvent.change(screen.getByLabelText("Fin de silencio"), { target: { value: "08:00" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar preferencias" }));

    await waitFor(() => expect(apiMock.put).toHaveBeenCalledTimes(1));
    const [, body] = apiMock.put.mock.calls[0];
    expect(body.quiet_hours).toEqual({ start: "22:00", end: "08:00", timezone: "Europe/Madrid" });
  });

  it("si la carga falla muestra el error en role=alert", async () => {
    // Issue #468, contrato Frontend: error de carga visible para el administrador
    apiMock.get.mockRejectedValue(new Error("Network Error"));

    render(<AdminNotificationPreferences />);

    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudieron cargar tus preferencias de notificaciones.");
  });

  it("si guardar falla muestra el error en role=alert", async () => {
    // Issue #468, contrato Frontend: error de guardado visible para el administrador
    apiMock.put.mockRejectedValue(new Error("Network Error"));

    render(<AdminNotificationPreferences />);

    // Issue #547: Guardar exige un cambio previo del usuario
    fireEvent.click(await screen.findByRole("switch", { name: "Registros" }));
    fireEvent.click(screen.getByRole("button", { name: "Guardar preferencias" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudieron guardar tus preferencias.");
    expect(screen.queryByRole("status")).toBeNull();
  });
});
