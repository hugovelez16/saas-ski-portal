import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, fireEvent, render, screen, waitFor, cleanup } from "@testing-library/react";

// Issue #547, contrato 3: boton "Guardar preferencias" de AdminNotificationPreferences deshabilitado sin
// cambios, habilitado con cambios, deshabilitado tras guardar con exito y aviso al salir.

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
  put: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  default: apiMock,
  describeLoadError: (_error: unknown, fallback: string) => fallback,
}));

const authMock = vi.hoisted(() => ({
  user: null as Record<string, unknown> | null,
}));

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: authMock.user }),
}));

import { AdminNotificationPreferences } from "@/components/push/admin-notification-preferences";
import { UnsavedChangesGuard } from "@/components/unsaved-changes-guard";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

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
  // El servidor devuelve lo que se envio: el borrador guardado coincide con el editado.
  apiMock.put.mockImplementation(async (_ruta: string, body: Partial<Wire>) => ({ data: makeWire(body) }));
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function botonGuardar() {
  return screen.getByRole("button", { name: "Guardar preferencias" });
}

describe("admin-notification-preferences: boton Guardar preferencias segun cambios", () => {
  it("deshabilitado al cargar sin cambios", async () => {
    // Issue #547, contrato 3: sin cambios no se puede guardar
    render(<AdminNotificationPreferences />);
    await screen.findByRole("switch", { name: "Registros" });
    expect(botonGuardar()).toBeDisabled();
  });

  it("se habilita al cambiar un interruptor", async () => {
    // Issue #547, contrato 3: un cambio del usuario ensucia el formulario
    render(<AdminNotificationPreferences />);
    fireEvent.click(await screen.findByRole("switch", { name: "Registros" }));
    expect(botonGuardar()).toBeEnabled();
  });

  it("se habilita al escribir inicio de silencio", async () => {
    // Issue #547, contrato 3: las horas de silencio cuentan como cambio
    render(<AdminNotificationPreferences />);
    fireEvent.change(await screen.findByLabelText("Inicio de silencio"), { target: { value: "22:00" } });
    expect(botonGuardar()).toBeEnabled();
  });

  it("vuelve a deshabilitarse tras guardar con exito", async () => {
    // Issue #547, contrato 3: tras guardar, el borrador coincide con lo guardado
    render(<AdminNotificationPreferences />);
    fireEvent.click(await screen.findByRole("switch", { name: "Registros" }));
    fireEvent.click(botonGuardar());

    await waitFor(() => expect(apiMock.put).toHaveBeenCalledTimes(1));
    expect(await screen.findByRole("status")).toHaveTextContent("Preferencias guardadas.");
    expect(botonGuardar()).toBeDisabled();
  });

  it("sigue habilitado si el guardado falla", async () => {
    // Issue #547, contrato 3: un error no marca el formulario como guardado
    apiMock.put.mockRejectedValue(new Error("Network Error"));
    render(<AdminNotificationPreferences />);
    fireEvent.click(await screen.findByRole("switch", { name: "Registros" }));
    fireEvent.click(botonGuardar());

    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudieron guardar tus preferencias.");
    expect(botonGuardar()).toBeEnabled();
  });

  it("con cambios sin guardar cancela beforeunload y sin cambios no", async () => {
    // Issue #547, contrato 3: aviso al salir solo con cambios sin guardar
    render(
      <>
        <UnsavedChangesGuard />
        <AdminNotificationPreferences />
      </>,
    );
    await screen.findByRole("switch", { name: "Registros" });

    const sinCambios = new Event("beforeunload", { cancelable: true });
    act(() => {
      window.dispatchEvent(sinCambios);
    });
    expect(sinCambios.defaultPrevented).toBe(false);

    fireEvent.click(screen.getByRole("switch", { name: "Registros" }));
    const conCambios = new Event("beforeunload", { cancelable: true });
    act(() => {
      window.dispatchEvent(conCambios);
    });
    expect(conCambios.defaultPrevented).toBe(true);
  });
});
