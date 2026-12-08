import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, cleanup } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Issue #98 (F3), criterio 6: formulario de difusion del manager.
// La API de push y la de miembros se mockean; el resto del componente es real.

vi.mock("@/lib/api/push", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/push")>()),
  sendBroadcast: vi.fn(),
}));

vi.mock("@/lib/api/v2/members", () => ({
  listMembers: vi.fn(),
}));

import { BroadcastForm } from "@/components/push/broadcast-form";
import { BroadcastRateLimitError, sendBroadcast } from "@/lib/api/push";
import { listMembers } from "@/lib/api/v2/members";

// jsdom no implementa ResizeObserver, que usan los componentes Radix (RadioGroup, Checkbox).
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const COMPANY_ID = "empresa-1";
const TITULO_VALIDO = "Pista 3 cerrada";
const CUERPO_VALIDO = "La pista 3 cierra a las 16:00";
const MENSAJE_LIMITE = /límite de difusiones/i;

function miembro(userId: string, nombre: string, activo = true) {
  return {
    user_id: userId,
    company_id: COMPANY_ID,
    role: "worker",
    is_active: activo,
    sort_order: 0,
    rates_config: {},
    is_gross: false,
    settings: {},
    joined_at: null,
    updated_at: null,
    user: { id: userId, email: `${userId}@example.test`, first_name: nombre, last_name: "Prueba", is_active: activo },
  };
}

const MIEMBROS = [
  miembro("usuario-1", "Ana"),
  miembro("usuario-2", "Luis"),
  miembro("usuario-3", "Marta", false),
];

function renderForm() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <BroadcastForm companyId={COMPANY_ID} />
    </QueryClientProvider>,
  );
}

function escribir(etiqueta: RegExp | string, valor: string) {
  fireEvent.change(screen.getByLabelText(etiqueta), { target: { value: valor } });
}

describe("BroadcastForm (difusion del manager)", () => {
  beforeEach(() => {
    vi.mocked(sendBroadcast).mockReset();
    vi.mocked(listMembers).mockReset();
    vi.mocked(listMembers).mockResolvedValue(MIEMBROS as never);
  });

  afterEach(() => {
    cleanup();
  });

  it("no envia y marca los campos obligatorios vacios", async () => {
    renderForm();

    fireEvent.click(screen.getByRole("button", { name: "Enviar aviso" }));

    expect(await screen.findByText("El título es obligatorio.")).toBeInTheDocument();
    expect(screen.getByText("El cuerpo es obligatorio.")).toBeInTheDocument();
    expect(sendBroadcast).not.toHaveBeenCalled();
  });

  it("rechaza un titulo de mas de 80 caracteres", async () => {
    renderForm();

    escribir(/título/i, "a".repeat(81));
    escribir(/cuerpo/i, CUERPO_VALIDO);
    fireEvent.click(screen.getByRole("button", { name: "Enviar aviso" }));

    expect(await screen.findByText("El título admite como máximo 80 caracteres.")).toBeInTheDocument();
    expect(sendBroadcast).not.toHaveBeenCalled();
  });

  it("rechaza un cuerpo de mas de 240 caracteres", async () => {
    renderForm();

    escribir(/título/i, TITULO_VALIDO);
    escribir(/cuerpo/i, "b".repeat(241));
    fireEvent.click(screen.getByRole("button", { name: "Enviar aviso" }));

    expect(await screen.findByText("El cuerpo admite como máximo 240 caracteres.")).toBeInTheDocument();
    expect(sendBroadcast).not.toHaveBeenCalled();
  });

  it("envia a todo el equipo por defecto y muestra el numero de avisos", async () => {
    vi.mocked(sendBroadcast).mockResolvedValue({ eventCount: 4 });
    renderForm();

    escribir(/título/i, TITULO_VALIDO);
    escribir(/cuerpo/i, CUERPO_VALIDO);
    fireEvent.click(screen.getByRole("button", { name: "Enviar aviso" }));

    await waitFor(() => {
      expect(sendBroadcast).toHaveBeenCalledWith(COMPANY_ID, {
        recipients: "all",
        title: TITULO_VALIDO,
        body: CUERPO_VALIDO,
      });
    });
    expect(await screen.findByText("Se han encolado 4 avisos.")).toBeInTheDocument();
  });

  it("envia solo a los miembros seleccionados y no ofrece a los inactivos", async () => {
    vi.mocked(sendBroadcast).mockResolvedValue({ eventCount: 1 });
    renderForm();

    fireEvent.click(screen.getByLabelText("Seleccionar miembros"));

    expect(await screen.findByLabelText(/Ana Prueba/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Marta/)).not.toBeInTheDocument();

    fireEvent.click(screen.getByLabelText(/Luis Prueba/));
    escribir(/título/i, TITULO_VALIDO);
    escribir(/cuerpo/i, CUERPO_VALIDO);
    fireEvent.click(screen.getByRole("button", { name: "Enviar aviso" }));

    await waitFor(() => {
      expect(sendBroadcast).toHaveBeenCalledWith(COMPANY_ID, {
        recipients: ["usuario-2"],
        title: TITULO_VALIDO,
        body: CUERPO_VALIDO,
      });
    });
  });

  it("no envia una seleccion vacia", async () => {
    renderForm();

    fireEvent.click(screen.getByLabelText("Seleccionar miembros"));
    await screen.findByLabelText(/Ana Prueba/);
    escribir(/título/i, TITULO_VALIDO);
    escribir(/cuerpo/i, CUERPO_VALIDO);
    fireEvent.click(screen.getByRole("button", { name: "Enviar aviso" }));

    expect(await screen.findByText("Selecciona al menos un miembro.")).toBeInTheDocument();
    expect(sendBroadcast).not.toHaveBeenCalled();
  });

  it("muestra una vista previa con el titulo y el cuerpo escritos", () => {
    renderForm();

    escribir(/título/i, TITULO_VALIDO);
    escribir(/cuerpo/i, CUERPO_VALIDO);

    const vistaPrevia = screen.getByTestId("broadcast-preview");
    expect(vistaPrevia).toHaveTextContent(TITULO_VALIDO);
    expect(vistaPrevia).toHaveTextContent(CUERPO_VALIDO);
  });

  it("muestra el mensaje de limite cuando la API responde 429", async () => {
    vi.mocked(sendBroadcast).mockRejectedValue(new BroadcastRateLimitError("Too many"));
    renderForm();

    escribir(/título/i, TITULO_VALIDO);
    escribir(/cuerpo/i, CUERPO_VALIDO);
    fireEvent.click(screen.getByRole("button", { name: "Enviar aviso" }));

    expect(await screen.findByText(MENSAJE_LIMITE)).toBeInTheDocument();
    expect(screen.queryByText("Se han encolado 1 aviso.")).not.toBeInTheDocument();
  });

  it("muestra el detalle del backend en otros errores", async () => {
    vi.mocked(sendBroadcast).mockRejectedValue(
      Object.assign(new Error("Bad request"), {
        response: { status: 422, data: { detail: "Destinatario no válido" } },
      }),
    );
    renderForm();

    escribir(/título/i, TITULO_VALIDO);
    escribir(/cuerpo/i, CUERPO_VALIDO);
    fireEvent.click(screen.getByRole("button", { name: "Enviar aviso" }));

    expect(await screen.findByText("Destinatario no válido")).toBeInTheDocument();
  });
});
