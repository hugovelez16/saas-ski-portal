import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { askAssistant } from "@/lib/api/v2/assistant";
import { AssistantChat, ASSISTANT_NAME } from "@/components/help/assistant-chat";

vi.mock("@/lib/api/v2/assistant", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/v2/assistant")>();
  return {
    ...actual,
    askAssistant: vi.fn(),
  };
});

const mockedAsk = vi.mocked(askAssistant);

function getInput() {
  return screen.getByRole("textbox", { name: "Pregunta" });
}

function getSend() {
  return screen.getByRole("button", { name: "Enviar" });
}

function ask(question: string) {
  fireEvent.change(getInput(), { target: { value: question } });
  fireEvent.click(getSend());
}

function httpError(status: number, retryAfter?: string) {
  const headers: Record<string, string> = {};
  if (retryAfter !== undefined) headers["retry-after"] = retryAfter;
  return Object.assign(new Error(`HTTP ${status}`), { response: { status, headers } });
}

describe("AssistantChat", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  // Seccion #254: el nombre visible del asistente
  it("exporta el nombre del asistente", () => {
    expect(ASSISTANT_NAME).toBe("Asistente de ayuda");
  });

  // Seccion #254: entrada de texto acotada a 2000 caracteres y boton Enviar
  it("muestra textarea 'Pregunta' con maxLength 2000 y boton Enviar deshabilitado si esta vacio", () => {
    render(<AssistantChat />);

    expect(getInput()).toHaveAttribute("maxlength", "2000");
    expect(getSend()).toBeDisabled();

    fireEvent.change(getInput(), { target: { value: "Hola" } });
    expect(getSend()).toBeEnabled();
  });

  // Seccion #254: al enviar se muestra la pregunta del usuario y la respuesta como texto
  it("muestra la pregunta del usuario y luego la respuesta del asistente", async () => {
    mockedAsk.mockResolvedValue("Pulsa Nuevo parte en el calendario");
    render(<AssistantChat />);

    ask("Como creo un parte?");

    expect(await screen.findByText("Pulsa Nuevo parte en el calendario")).toBeInTheDocument();
    expect(screen.getByText("Como creo un parte?")).toBeInTheDocument();
    expect(mockedAsk).toHaveBeenCalledWith("Como creo un parte?", []);
  });

  // Seccion #254: mientras carga se muestra 'Pensando...' y se bloquea el envio
  it("muestra 'Pensando...' y bloquea el envio mientras carga", async () => {
    let resolveAnswer: (value: string) => void = () => undefined;
    mockedAsk.mockReturnValue(
      new Promise<string>((resolve) => {
        resolveAnswer = resolve;
      }),
    );
    render(<AssistantChat />);

    ask("Pregunta lenta");

    expect(await screen.findByText("Pensando...")).toBeInTheDocument();
    expect(getSend()).toBeDisabled();

    fireEvent.change(getInput(), { target: { value: "Otra pregunta" } });
    fireEvent.click(getSend());
    expect(mockedAsk).toHaveBeenCalledTimes(1);

    await act(async () => {
      resolveAnswer("Respuesta tardia");
    });
    await waitFor(() => expect(screen.queryByText("Pensando...")).not.toBeInTheDocument());
  });

  // Seccion #254: la respuesta se renderiza como texto plano, nunca como HTML
  it("renderiza la respuesta como texto literal, sin elementos script ni b en el DOM", async () => {
    mockedAsk.mockResolvedValue("<script>alert(1)</script> y <b>x</b>");
    const { container } = render(<AssistantChat />);

    ask("Pregunta con marcado");

    expect(await screen.findByText("<script>alert(1)</script> y <b>x</b>")).toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
  });

  // Seccion #254: el historial previo se envia sin la pregunta actual
  it("envia el historial de turnos previos y la pregunta nueva como question", async () => {
    mockedAsk.mockResolvedValueOnce("Respuesta 1").mockResolvedValueOnce("Respuesta 2");
    render(<AssistantChat />);

    ask("Pregunta 1");
    await screen.findByText("Respuesta 1");

    ask("Pregunta 2");
    await screen.findByText("Respuesta 2");

    expect(mockedAsk).toHaveBeenLastCalledWith("Pregunta 2", [
      { role: "user", content: "Pregunta 1" },
      { role: "assistant", content: "Respuesta 1" },
    ]);
  });

  // Seccion #254: error generico en role="alert"
  it("muestra el error generico en role alert", async () => {
    mockedAsk.mockRejectedValue(new Error("network"));
    render(<AssistantChat />);

    ask("Pregunta fallida");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("No se ha podido obtener respuesta. Intentalo de nuevo.");
  });

  // Seccion #254: 429 con cabecera Retry-After indica los segundos de espera
  it("ante 429 con retry-after indica el limite y los 30 segundos", async () => {
    mockedAsk.mockRejectedValue(httpError(429, "30"));
    render(<AssistantChat />);

    ask("Pregunta limitada");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/limite/);
    expect(alert).toHaveTextContent(/30 segundos/);
  });

  // Seccion #254: 429 sin cabecera Retry-After indica que pruebe mas tarde
  it("ante 429 sin cabecera indica el limite y que lo intente mas tarde", async () => {
    mockedAsk.mockRejectedValue(httpError(429));
    render(<AssistantChat />);

    ask("Pregunta limitada");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/limite/);
    expect(alert).toHaveTextContent(/mas tarde/);
  });

  // Seccion #254: 503 indica que el servicio no esta disponible
  it("ante 503 indica que el asistente no esta disponible", async () => {
    mockedAsk.mockRejectedValue(httpError(503));
    render(<AssistantChat />);

    ask("Pregunta en mantenimiento");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/no esta disponible/);
  });

  // Seccion #254: tras un error la pregunta permanece y se puede reintentar
  it("tras un error mantiene la pregunta en la conversacion y permite reintentar", async () => {
    mockedAsk.mockRejectedValueOnce(new Error("network")).mockResolvedValueOnce("Respuesta tras reintento");
    render(<AssistantChat />);

    ask("Pregunta que falla");
    await screen.findByRole("alert");

    expect(screen.getByText("Pregunta que falla")).toBeInTheDocument();

    ask("Pregunta que falla");
    expect(await screen.findByText("Respuesta tras reintento")).toBeInTheDocument();
    // El turno fallido no es un intercambio completo: no entra en el historial
    expect(mockedAsk).toHaveBeenLastCalledWith("Pregunta que falla", []);
  });
});
