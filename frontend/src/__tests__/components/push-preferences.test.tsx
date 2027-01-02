import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, cleanup } from "@testing-library/react";

// Issue #99, contrato seccion "Frontend": PushPreferences (interruptores por tipo,
// interruptor general, horas de silencio, baja en un clic) y PushInvitation
// (aviso tras el primer login, una sola vez, bandera en localStorage).
// El modulo de API se mockea; companyId y userId se generan por test.

const pushApi = vi.hoisted(() => ({
  getPushPreferences: vi.fn(),
  savePushPreferences: vi.fn(),
}));

vi.mock("@/lib/api/push", () => pushApi);

// Issue #447: PushInvitation lee useAuth().user?.isReadOnlyView (suplantacion).
const authMock = vi.hoisted(() => ({
  user: null as Record<string, unknown> | null,
}));

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: authMock.user }),
}));

import { PushPreferences, PushInvitation } from "@/components/push/push-preferences";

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

const INVITATION_KEY_PREFIX = "push-invitation-seen";

function invitationKey(userId: string, companyId: string) {
  return `${INVITATION_KEY_PREFIX}:${userId}:${companyId}`;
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
  pushApi.savePushPreferences.mockImplementation(async (_company: string, data: Prefs) =>
    makePrefs(data),
  );
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("push-preferences: PushPreferences", () => {
  it("renderiza los interruptores por tipo con los valores cargados", async () => {
    // Issue #99, contrato Frontend: interruptores por tipo (avisos de turno, difusiones)
    pushApi.getPushPreferences.mockResolvedValue(
      makePrefs({ pushEnabled: true, pushWorkLogs: true, pushBroadcasts: false }),
    );

    render(<PushPreferences companyId={companyId} userId={userId} />);

    expect(await screen.findByRole("switch", { name: /avisos de turno/i })).toBeChecked();
    expect(screen.getByRole("switch", { name: /difusiones/i })).not.toBeChecked();
    expect(pushApi.getPushPreferences).toHaveBeenCalledWith(companyId);
  });

  it("cambiar un interruptor y guardar envia los campos camelCase a savePushPreferences", async () => {
    // Issue #99, contrato Frontend: guardar llama a savePushPreferences(companyId, ...)
    render(<PushPreferences companyId={companyId} userId={userId} />);

    const workLogs = await screen.findByRole("switch", { name: /avisos de turno/i });
    fireEvent.click(workLogs);
    fireEvent.click(screen.getByRole("button", { name: /guardar/i }));

    await waitFor(() => expect(pushApi.savePushPreferences).toHaveBeenCalledTimes(1));
    const [calledCompanyId, body] = pushApi.savePushPreferences.mock.calls[0];
    expect(calledCompanyId).toBe(companyId);
    expect(body).toEqual(
      expect.objectContaining({
        pushEnabled: true,
        pushWorkLogs: false,
        pushBroadcasts: true,
      }),
    );
  });

  it("el selector de horas de silencio permite fijar inicio, fin y zona y los envia en quietHours", async () => {
    // Issue #99, contrato Frontend: selector de horas de silencio (inicio, fin, zona)
    render(<PushPreferences companyId={companyId} userId={userId} />);

    fireEvent.change(await screen.findByLabelText(/inicio de silencio/i), {
      target: { value: "22:00" },
    });
    fireEvent.change(screen.getByLabelText(/fin de silencio/i), {
      target: { value: "08:00" },
    });
    fireEvent.change(screen.getByLabelText(/zona horaria/i), {
      target: { value: "Europe/Madrid" },
    });
    fireEvent.click(screen.getByRole("button", { name: /guardar/i }));

    await waitFor(() => expect(pushApi.savePushPreferences).toHaveBeenCalledTimes(1));
    const [calledCompanyId, body] = pushApi.savePushPreferences.mock.calls[0];
    expect(calledCompanyId).toBe(companyId);
    expect(body.quietHours).toEqual({
      start: "22:00",
      end: "08:00",
      timezone: "Europe/Madrid",
    });
  });

  it("el boton de baja guarda pushEnabled=false en un clic, sin confirmacion", async () => {
    // Issue #99, contrato Frontend: boton de baja en un clic que guarda pushEnabled=false sin confirmacion
    const confirmSpy = vi.spyOn(window, "confirm");

    render(<PushPreferences companyId={companyId} userId={userId} />);

    fireEvent.click(await screen.findByRole("button", { name: /desactivar notificaciones/i }));

    await waitFor(() => expect(pushApi.savePushPreferences).toHaveBeenCalledTimes(1));
    const [calledCompanyId, body] = pushApi.savePushPreferences.mock.calls[0];
    expect(calledCompanyId).toBe(companyId);
    expect(body).toEqual(expect.objectContaining({ pushEnabled: false }));
    expect(confirmSpy).not.toHaveBeenCalled();
  });

  it("no muestra el boton de quitar horas de silencio cuando no hay horas guardadas", async () => {
    render(<PushPreferences companyId={companyId} userId={userId} />);

    await screen.findByLabelText(/inicio de silencio/i);
    expect(screen.queryByRole("button", { name: /quitar horas de silencio/i })).toBeNull();
  });

  it("quitar horas de silencio guardadas vacia inicio y fin y al guardar envia quietHours null", async () => {
    pushApi.getPushPreferences.mockResolvedValue(
      makePrefs({
        quietHours: { start: "22:00", end: "08:00", timezone: "Europe/Madrid" },
      }),
    );

    render(<PushPreferences companyId={companyId} userId={userId} />);

    const botonQuitar = await screen.findByRole("button", { name: /quitar horas de silencio/i });
    expect(botonQuitar).toHaveAttribute("type", "button");
    expect(botonQuitar.className).toContain("min-h-11");

    fireEvent.click(botonQuitar);

    expect(screen.getByLabelText(/inicio de silencio/i)).toHaveValue("");
    expect(screen.getByLabelText(/fin de silencio/i)).toHaveValue("");
    expect(pushApi.savePushPreferences).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: /guardar/i }));

    await waitFor(() => expect(pushApi.savePushPreferences).toHaveBeenCalledTimes(1));
    const [calledCompanyId, body] = pushApi.savePushPreferences.mock.calls[0];
    expect(calledCompanyId).toBe(companyId);
    expect(body.quietHours).toBeNull();

    await waitFor(() =>
      expect(screen.queryByRole("button", { name: /quitar horas de silencio/i })).toBeNull(),
    );
  });

  it("mantiene la validacion de horas de silencio: exige inicio y fin a la vez y rechaza horas iguales", async () => {
    render(<PushPreferences companyId={companyId} userId={userId} />);

    fireEvent.change(await screen.findByLabelText(/inicio de silencio/i), {
      target: { value: "22:00" },
    });
    fireEvent.click(screen.getByRole("button", { name: /guardar/i }));

    expect(screen.getByRole("alert")).toHaveTextContent(/inicio y el fin de silencio/i);
    expect(pushApi.savePushPreferences).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText(/fin de silencio/i), {
      target: { value: "22:00" },
    });
    fireEvent.click(screen.getByRole("button", { name: /guardar/i }));

    expect(screen.getByRole("alert")).toHaveTextContent(/no pueden coincidir/i);
    expect(pushApi.savePushPreferences).not.toHaveBeenCalled();
  });
});

describe("push-preferences: PushInvitation", () => {
  it("se muestra cuando pushEnabled es falso y no hay bandera en localStorage", async () => {
    // Issue #99, contrato Frontend: invitacion tras el primer login
    pushApi.getPushPreferences.mockResolvedValue(makePrefs({ pushEnabled: false }));

    render(<PushInvitation companyId={companyId} userId={userId} />);

    expect(await screen.findByRole("button", { name: /activar/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /ahora no|descartar|cerrar/i })).toBeInTheDocument();
  });

  it("no se muestra cuando pushEnabled es verdadero", async () => {
    // Issue #99, contrato Frontend: la invitacion solo aplica si pushEnabled es falso
    pushApi.getPushPreferences.mockResolvedValue(makePrefs({ pushEnabled: true }));

    render(<PushInvitation companyId={companyId} userId={userId} />);

    await waitFor(() => expect(pushApi.getPushPreferences).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: /ahora no|descartar|cerrar/i })).toBeNull();
  });

  it("al descartarla escribe la bandera y no vuelve a mostrarse en un segundo render", async () => {
    // Issue #99, contrato Frontend: bandera push-invitation-seen:<userId>:<companyId>
    pushApi.getPushPreferences.mockResolvedValue(makePrefs({ pushEnabled: false }));

    const first = render(<PushInvitation companyId={companyId} userId={userId} />);
    fireEvent.click(await screen.findByRole("button", { name: /ahora no|descartar|cerrar/i }));

    expect(localStorage.getItem(invitationKey(userId, companyId))).not.toBeNull();
    first.unmount();

    render(<PushInvitation companyId={companyId} userId={userId} />);
    await waitFor(() => expect(pushApi.getPushPreferences).toHaveBeenCalledTimes(2));
    expect(screen.queryByRole("button", { name: /ahora no|descartar|cerrar/i })).toBeNull();
  });

  it("al activarla escribe la bandera y no vuelve a mostrarse en un segundo render", async () => {
    // Issue #99, contrato Frontend: activar tambien escribe la bandera
    pushApi.getPushPreferences.mockResolvedValue(makePrefs({ pushEnabled: false }));

    const first = render(<PushInvitation companyId={companyId} userId={userId} />);
    fireEvent.click(await screen.findByRole("button", { name: /activar/i }));

    await waitFor(() =>
      expect(localStorage.getItem(invitationKey(userId, companyId))).not.toBeNull(),
    );
    first.unmount();

    render(<PushInvitation companyId={companyId} userId={userId} />);
    await waitFor(() => expect(pushApi.getPushPreferences).toHaveBeenCalledTimes(2));
    expect(screen.queryByRole("button", { name: /activar/i })).toBeNull();
  });

  it("no se muestra si la bandera ya existe", async () => {
    // Issue #99, contrato Frontend: con la bandera escrita la invitacion no aparece
    localStorage.setItem(invitationKey(userId, companyId), "1");
    pushApi.getPushPreferences.mockResolvedValue(makePrefs({ pushEnabled: false }));

    render(<PushInvitation companyId={companyId} userId={userId} />);

    await waitFor(() => expect(pushApi.getPushPreferences).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: /ahora no|descartar|cerrar/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /activar/i })).toBeNull();
  });

  it("si localStorage falla al escribir la bandera, descartar no lanza error", async () => {
    // Issue #99, contrato Frontend: la bandera se escribe con try/catch
    pushApi.getPushPreferences.mockResolvedValue(makePrefs({ pushEnabled: false }));
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("QuotaExceededError");
    });

    render(<PushInvitation companyId={companyId} userId={userId} />);
    const dismiss = await screen.findByRole("button", { name: /ahora no|descartar|cerrar/i });

    expect(() => fireEvent.click(dismiss)).not.toThrow();
  });

  // Issue #447: en suplantacion la invitacion no se renderiza ni se pide preferencia alguna.
  it("con isReadOnlyView no renderiza nada y no llama a getPushPreferences", async () => {
    // R-ACC-101 (#447): en solo lectura no se suscribe el dispositivo
    authMock.user = { id: userId, activeRole: "worker", isImpersonated: true, isReadOnlyView: true };
    pushApi.getPushPreferences.mockResolvedValue(makePrefs({ pushEnabled: false }));

    const { container } = render(<PushInvitation companyId={companyId} userId={userId} />);

    expect(container).toBeEmptyDOMElement();
    expect(pushApi.getPushPreferences).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: /activar/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /ahora no|descartar|cerrar/i })).toBeNull();
  });

  it("sin isReadOnlyView la invitacion sigue apareciendo", async () => {
    // #447 regla: fuera del modo, igual que antes
    authMock.user = { id: userId, activeRole: "worker", isReadOnlyView: false };
    pushApi.getPushPreferences.mockResolvedValue(makePrefs({ pushEnabled: false }));

    render(<PushInvitation companyId={companyId} userId={userId} />);

    expect(await screen.findByRole("button", { name: /activar/i })).toBeInTheDocument();
    expect(pushApi.getPushPreferences).toHaveBeenCalledWith(companyId);
  });

  // Issue #558: aviso de turnos compacto. El texto visible de la invitacion es fijo.
  it("muestra el texto compacto exacto de la invitacion", async () => {
    // Issue #558, criterio 1: texto visible exacto de la invitacion
    pushApi.getPushPreferences.mockResolvedValue(makePrefs({ pushEnabled: false }));

    render(<PushInvitation companyId={companyId} userId={userId} />);
    await screen.findByRole("button", { name: /activar/i });

    expect(
      screen.getByText("Avisos de turno. Actívalos aquí y en tu Perfil."),
    ).toBeInTheDocument();
  });

  it("no muestra los textos antiguos de la invitacion", async () => {
    // Issue #558, criterio 1: retirados "Avisos de turno en este dispositivo" y "seccion Notificaciones de tu perfil"
    pushApi.getPushPreferences.mockResolvedValue(makePrefs({ pushEnabled: false }));

    render(<PushInvitation companyId={companyId} userId={userId} />);
    await screen.findByRole("button", { name: /activar/i });

    expect(screen.queryByText(/Avisos de turno en este dispositivo/)).toBeNull();
    expect(screen.queryByText(/sección Notificaciones de tu perfil/)).toBeNull();
  });

  it("los botones Activar y Ahora no tienen zona tactil minima de 44 px (min-h-11)", async () => {
    // Issue #558, criterio 2: zona tactil de 44 px en los dos botones de la invitacion
    pushApi.getPushPreferences.mockResolvedValue(makePrefs({ pushEnabled: false }));

    render(<PushInvitation companyId={companyId} userId={userId} />);

    expect(await screen.findByRole("button", { name: /activar/i })).toHaveClass("min-h-11");
    expect(screen.getByRole("button", { name: /ahora no/i })).toHaveClass("min-h-11");
  });
});
