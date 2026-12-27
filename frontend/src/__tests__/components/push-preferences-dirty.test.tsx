import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, fireEvent, render, screen, waitFor, cleanup } from "@testing-library/react";

// Issue #547, contrato 3: boton "Guardar preferencias" de PushPreferences deshabilitado sin cambios,
// habilitado con cambios, deshabilitado tras guardar con exito y aviso al salir (UnsavedChangesGuard).

const pushApi = vi.hoisted(() => ({
  getPushPreferences: vi.fn(),
  savePushPreferences: vi.fn(),
}));

vi.mock("@/lib/api/push", () => pushApi);

const authMock = vi.hoisted(() => ({
  user: null as Record<string, unknown> | null,
}));

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: authMock.user }),
}));

import { PushPreferences } from "@/components/push/push-preferences";
import { UnsavedChangesGuard } from "@/components/unsaved-changes-guard";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

type Prefs = {
  pushEnabled: boolean;
  pushWorkLogs: boolean;
  pushBroadcasts: boolean;
  quietHours: { start: string; end: string; timezone: string } | null;
  consentAt: string | null;
  consentRevokedAt: string | null;
};

function makePrefs(overrides: Partial<Prefs> = {}): Prefs {
  return {
    pushEnabled: true,
    pushWorkLogs: true,
    pushBroadcasts: true,
    quietHours: null,
    consentAt: null,
    consentRevokedAt: null,
    ...overrides,
  };
}

let companyId: string;
let userId: string;

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  companyId = crypto.randomUUID();
  userId = crypto.randomUUID();
  authMock.user = { id: userId, activeRole: "worker", isReadOnlyView: false };
  pushApi.getPushPreferences.mockResolvedValue(makePrefs());
  pushApi.savePushPreferences.mockImplementation(async (_company: string, data: Prefs) => makePrefs(data));
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function botonGuardar() {
  return screen.getByRole("button", { name: "Guardar preferencias" });
}

describe("push-preferences: boton Guardar preferencias segun cambios", () => {
  it("deshabilitado al cargar sin cambios", async () => {
    // Issue #547, contrato 3: sin cambios no se puede guardar
    render(<PushPreferences companyId={companyId} userId={userId} />);
    await screen.findByRole("switch", { name: /avisos de turno/i });
    expect(botonGuardar()).toBeDisabled();
  });

  it("se habilita al cambiar un interruptor", async () => {
    // Issue #547, contrato 3: un cambio del usuario ensucia el formulario
    render(<PushPreferences companyId={companyId} userId={userId} />);
    fireEvent.click(await screen.findByRole("switch", { name: /avisos de turno/i }));
    expect(botonGuardar()).toBeEnabled();
  });

  it("se habilita al escribir horas de silencio", async () => {
    // Issue #547, contrato 3: el tramo de silencio tambien cuenta como cambio
    render(<PushPreferences companyId={companyId} userId={userId} />);
    fireEvent.change(await screen.findByLabelText(/inicio de silencio/i), { target: { value: "22:00" } });
    expect(botonGuardar()).toBeEnabled();
  });

  it("vuelve a deshabilitarse tras guardar con exito", async () => {
    // Issue #547, contrato 3: tras guardar, el borrador coincide con lo guardado
    render(<PushPreferences companyId={companyId} userId={userId} />);
    fireEvent.click(await screen.findByRole("switch", { name: /avisos de turno/i }));
    fireEvent.click(botonGuardar());

    await waitFor(() => expect(pushApi.savePushPreferences).toHaveBeenCalledTimes(1));
    expect(await screen.findByRole("status")).toHaveTextContent("Preferencias guardadas.");
    expect(botonGuardar()).toBeDisabled();
  });

  it("sigue habilitado si el guardado falla", async () => {
    // Issue #547, contrato 3: un error no marca el formulario como guardado
    pushApi.savePushPreferences.mockRejectedValue(new Error("Network Error"));
    render(<PushPreferences companyId={companyId} userId={userId} />);
    fireEvent.click(await screen.findByRole("switch", { name: /avisos de turno/i }));
    fireEvent.click(botonGuardar());

    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(botonGuardar()).toBeEnabled();
  });
});

describe("push-preferences: aviso al salir", () => {
  it("con cambios sin guardar cancela beforeunload", async () => {
    // Issue #547, contrato 3: el formulario llama a useUnsavedChanges(dirty)
    render(
      <>
        <UnsavedChangesGuard />
        <PushPreferences companyId={companyId} userId={userId} />
      </>,
    );
    fireEvent.click(await screen.findByRole("switch", { name: /avisos de turno/i }));

    const evento = new Event("beforeunload", { cancelable: true });
    act(() => {
      window.dispatchEvent(evento);
    });
    expect(evento.defaultPrevented).toBe(true);
  });

  it("sin cambios no cancela beforeunload", async () => {
    // Issue #547, contrato 3: sin cambios no hay aviso
    render(
      <>
        <UnsavedChangesGuard />
        <PushPreferences companyId={companyId} userId={userId} />
      </>,
    );
    await screen.findByRole("switch", { name: /avisos de turno/i });

    const evento = new Event("beforeunload", { cancelable: true });
    act(() => {
      window.dispatchEvent(evento);
    });
    expect(evento.defaultPrevented).toBe(false);
  });
});
