import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, cleanup, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Issue #128: feed iCal por membresia. CalendarFeedSettings muestra y gestiona
// el enlace de solo lectura del calendario de turnos del usuario.
// El cliente de API y el contexto de autenticacion se mockean; el token se
// genera en el propio test con crypto.randomUUID(), nunca como literal.

const calendarApi = vi.hoisted(() => ({
  getCalendarFeedStatus: vi.fn(),
  createCalendarFeedToken: vi.fn(),
  revokeCalendarFeedToken: vi.fn(),
}));

const authState = vi.hoisted(() => ({
  user: null as null | Record<string, unknown>,
}));

vi.mock("@/lib/api/v2/calendar-feed", () => calendarApi);

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: authState.user }),
}));

import { CalendarFeedSettings } from "@/components/calendar-feed/calendar-feed-settings";

const FECHA_ALTA = "2026-12-01T10:00:00";

function nuevoToken() {
  const token = crypto.randomUUID();
  return { token, urlPath: `/api/v2/calendar/${token}.ics`, createdAt: FECHA_ALTA };
}

function urlAbsoluta(urlPath: string) {
  return `${window.location.origin}${urlPath}`;
}

function usuario(overrides: Record<string, unknown> = {}) {
  return {
    activeCompanyId: crypto.randomUUID(),
    isImpersonated: false,
    viewAs: null,
    ...overrides,
  };
}

// Estado de servidor simulado: el GET de estado nunca devuelve el token.
function simularEstadoServidor(activoInicial: boolean) {
  let activo = activoInicial;
  calendarApi.getCalendarFeedStatus.mockImplementation(async () => ({
    active: activo,
    createdAt: activo ? FECHA_ALTA : null,
  }));
  calendarApi.revokeCalendarFeedToken.mockImplementation(async () => {
    activo = false;
  });
  calendarApi.createCalendarFeedToken.mockImplementation(async () => {
    activo = true;
    return nuevoToken();
  });
}

function renderSettings(companyName?: string | null) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <CalendarFeedSettings companyName={companyName} />
    </QueryClientProvider>,
  );
}

function confirmarEnDialogo(texto: "Confirmar" | "Cancelar") {
  const dialogo = screen.getByRole("dialog");
  return within(dialogo).getByRole("button", { name: texto });
}

let writeText: ReturnType<typeof vi.fn>;

beforeEach(() => {
  vi.clearAllMocks();
  authState.user = usuario();
  simularEstadoServidor(false);
  writeText = vi.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText },
  });
});

afterEach(() => {
  cleanup();
});

describe("CalendarFeedSettings", () => {
  it("muestra el titulo y el nombre de la empresa cuando se recibe", async () => {
    // R-ACC-99, #128: el componente identifica el calendario y la empresa a la que pertenece
    renderSettings("Escuela Norte");

    expect(await screen.findByText("Calendario de turnos")).toBeInTheDocument();
    expect(screen.getByText(/Escuela Norte/)).toBeInTheDocument();
  });

  it("sin empresa activa pide seleccionar una y no ofrece acciones", async () => {
    // R-ACC-33, R-ACC-99, #128: sin empresa activa no hay feed que gestionar
    authState.user = usuario({ activeCompanyId: null });

    renderSettings();

    expect(await screen.findByText(/Selecciona una empresa/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^generar enlace$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /regenerar enlace/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /revocar enlace/i })).not.toBeInTheDocument();
    expect(calendarApi.createCalendarFeedToken).not.toHaveBeenCalled();
  });

  it("con impersonacion es solo lectura y no ofrece acciones", async () => {
    // R-ACC-66, R-ACC-99, #128: un administrador que suplanta a un usuario no genera ni revoca enlaces
    authState.user = usuario({ isImpersonated: true });

    renderSettings();

    expect(await screen.findByText(/solo lectura/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^generar enlace$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /regenerar enlace/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /revocar enlace/i })).not.toBeInTheDocument();
    expect(calendarApi.createCalendarFeedToken).not.toHaveBeenCalled();
  });

  it("con viewAs activo es solo lectura y no ofrece acciones", async () => {
    // R-ACC-66, R-ACC-99, #128: la vista como otro rol tampoco permite gestionar el enlace
    authState.user = usuario({ viewAs: "worker" });

    renderSettings();

    expect(await screen.findByText(/solo lectura/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^generar enlace$/i })).not.toBeInTheDocument();
    expect(calendarApi.createCalendarFeedToken).not.toHaveBeenCalled();
  });

  it("sin enlace activo muestra Generar enlace y no pide la URL al cargar", async () => {
    // R-ACC-99, R-ACC-97, #128: el GET de estado no devuelve token, la URL solo llega al generar
    simularEstadoServidor(false);

    renderSettings();

    expect(await screen.findByRole("button", { name: /^generar enlace$/i })).toBeInTheDocument();
    expect(calendarApi.getCalendarFeedStatus).toHaveBeenCalled();
    expect(calendarApi.createCalendarFeedToken).not.toHaveBeenCalled();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("al generar muestra la URL absoluta una vez, con Copiar aviso de solo se muestra una vez", async () => {
    // R-ACC-97, R-ACC-99, #128: generar crea el token sin confirmacion y muestra la URL completa
    simularEstadoServidor(false);
    const creado = nuevoToken();
    calendarApi.createCalendarFeedToken.mockResolvedValue(creado);

    renderSettings();
    fireEvent.click(await screen.findByRole("button", { name: /^generar enlace$/i }));

    await waitFor(() => {
      expect(calendarApi.createCalendarFeedToken).toHaveBeenCalledTimes(1);
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    const campo = await screen.findByDisplayValue(urlAbsoluta(creado.urlPath));
    expect(campo).toHaveAttribute("readOnly");
    expect(screen.getByText(/solo se muestra una vez/i)).toBeInTheDocument();
  });

  it("el boton Copiar escribe la URL absoluta en el portapapeles", async () => {
    // R-ACC-99, #128: Copiar entrega la URL completa al portapapeles
    simularEstadoServidor(false);
    const creado = nuevoToken();
    calendarApi.createCalendarFeedToken.mockResolvedValue(creado);

    renderSettings();
    fireEvent.click(await screen.findByRole("button", { name: /^generar enlace$/i }));
    fireEvent.click(await screen.findByRole("button", { name: /copiar/i }));

    await waitFor(() => {
      expect(writeText).toHaveBeenCalledWith(urlAbsoluta(creado.urlPath));
    });
  });

  it("con enlace activo muestra estado y botones Regenerar y Revocar sin mostrar la URL", async () => {
    // R-ACC-99, R-ACC-97, #128: el estado activo no expone el token; solo el texto y las acciones
    simularEstadoServidor(true);

    renderSettings();

    expect(await screen.findByText(/enlace activo/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /regenerar enlace/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /revocar enlace/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^generar enlace$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(calendarApi.createCalendarFeedToken).not.toHaveBeenCalled();
  });

  it("regenerar pide confirmacion; cancelar no llama a la API", async () => {
    // R-ACC-99, #128: regenerar invalida el enlace anterior, por eso exige confirmacion
    simularEstadoServidor(true);

    renderSettings();
    fireEvent.click(await screen.findByRole("button", { name: /regenerar enlace/i }));

    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    fireEvent.click(confirmarEnDialogo("Cancelar"));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(calendarApi.createCalendarFeedToken).not.toHaveBeenCalled();
    expect(calendarApi.revokeCalendarFeedToken).not.toHaveBeenCalled();
  });

  it("regenerar tras confirmar llama a createCalendarFeedToken y muestra la nueva URL", async () => {
    // R-ACC-99, R-ACC-97, #128: tras regenerar se muestra la URL nueva igual que al generar
    simularEstadoServidor(true);
    const nuevo = nuevoToken();
    calendarApi.createCalendarFeedToken.mockResolvedValue(nuevo);

    renderSettings();
    fireEvent.click(await screen.findByRole("button", { name: /regenerar enlace/i }));
    fireEvent.click(confirmarEnDialogo("Confirmar"));

    await waitFor(() => {
      expect(calendarApi.createCalendarFeedToken).toHaveBeenCalledTimes(1);
    });
    expect(calendarApi.revokeCalendarFeedToken).not.toHaveBeenCalled();
    expect(await screen.findByDisplayValue(urlAbsoluta(nuevo.urlPath))).toBeInTheDocument();
    expect(screen.getByText(/solo se muestra una vez/i)).toBeInTheDocument();
  });

  it("revocar pide confirmacion; cancelar no llama a la API", async () => {
    // R-ACC-99, #128: revocar corta el acceso de las apps externas, exige confirmacion
    simularEstadoServidor(true);

    renderSettings();
    fireEvent.click(await screen.findByRole("button", { name: /revocar enlace/i }));

    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    fireEvent.click(confirmarEnDialogo("Cancelar"));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(calendarApi.revokeCalendarFeedToken).not.toHaveBeenCalled();
    expect(calendarApi.createCalendarFeedToken).not.toHaveBeenCalled();
    expect(screen.getByText(/enlace activo/i)).toBeInTheDocument();
  });

  it("revocar tras confirmar llama a revokeCalendarFeedToken y vuelve a Generar enlace", async () => {
    // R-ACC-99, #128: tras revocar el estado vuelve a inactivo y se ofrece Generar enlace
    simularEstadoServidor(true);

    renderSettings();
    fireEvent.click(await screen.findByRole("button", { name: /revocar enlace/i }));
    fireEvent.click(confirmarEnDialogo("Confirmar"));

    await waitFor(() => {
      expect(calendarApi.revokeCalendarFeedToken).toHaveBeenCalledTimes(1);
    });
    expect(calendarApi.createCalendarFeedToken).not.toHaveBeenCalled();
    expect(await screen.findByRole("button", { name: /^generar enlace$/i })).toBeInTheDocument();
  });
});
