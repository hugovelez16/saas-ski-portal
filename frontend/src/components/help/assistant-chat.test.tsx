import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, act, within } from "@testing-library/react";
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
    expect(alert).toHaveTextContent("No se ha podido obtener respuesta. Inténtalo de nuevo.");
  });

  // Seccion #254: 429 con cabecera Retry-After indica los segundos de espera
  it("ante 429 con retry-after indica el limite y los 30 segundos", async () => {
    mockedAsk.mockRejectedValue(httpError(429, "30"));
    render(<AssistantChat />);

    ask("Pregunta limitada");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/límite/);
    expect(alert).toHaveTextContent(/30 segundos/);
  });

  // Seccion #254: 429 sin cabecera Retry-After indica que pruebe mas tarde
  it("ante 429 sin cabecera indica el limite y que lo intente mas tarde", async () => {
    mockedAsk.mockRejectedValue(httpError(429));
    render(<AssistantChat />);

    ask("Pregunta limitada");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/límite/);
    expect(alert).toHaveTextContent(/más tarde/);
  });

  // Seccion #254: 503 indica que el servicio no esta disponible
  it("ante 503 indica que el asistente no esta disponible", async () => {
    mockedAsk.mockRejectedValue(httpError(503));
    render(<AssistantChat />);

    ask("Pregunta en mantenimiento");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/no está disponible/);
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

  // Seccion #310: textos de bienvenida y ejemplos de preguntas del asistente
  const WELCOME = "¿En qué puedo ayudarte?";
  const EXAMPLES = [
    "¿Cómo registro una jornada?",
    "¿Cómo cambio de empresa?",
    "¿Dónde veo mis turnos?",
  ] as const;

  function welcomeBubble(): HTMLElement {
    const bubble = screen.getByText(WELCOME).closest<HTMLElement>('[data-role="assistant"]');
    if (bubble === null) throw new Error("La bienvenida no esta en una burbuja del asistente");
    return bubble;
  }

  // Seccion #310: el mensaje de bienvenida del asistente es visible al abrir el chat
  it("muestra el mensaje de bienvenida del asistente al abrir", () => {
    render(<AssistantChat />);

    expect(screen.getByText(WELCOME)).toBeInTheDocument();
  });

  // Seccion #310: el texto de bienvenida anterior ya no se muestra
  it("no muestra el texto antiguo de bienvenida", () => {
    render(<AssistantChat />);

    expect(
      screen.queryByText("Escribe una pregunta sobre cómo usar la aplicación."),
    ).not.toBeInTheDocument();
  });

  // Seccion #310: los ejemplos son botones dentro de la bienvenida
  it.each(EXAMPLES)("muestra el ejemplo '%s' como boton dentro de la bienvenida", (example) => {
    render(<AssistantChat />);

    expect(within(welcomeBubble()).getByRole("button", { name: example })).toBeInTheDocument();
  });

  // Seccion #310: pulsar un ejemplo envia esa pregunta con historial vacio
  it.each(EXAMPLES)("al pulsar el ejemplo '%s' se envia esa pregunta", async (example) => {
    mockedAsk.mockResolvedValue("Respuesta de ejemplo");
    render(<AssistantChat />);

    fireEvent.click(within(welcomeBubble()).getByRole("button", { name: example }));

    expect(mockedAsk).toHaveBeenCalledWith(example, []);
    expect(await screen.findByText("Respuesta de ejemplo")).toBeInTheDocument();
  });

  // Seccion #310: la bienvenida sigue como primer mensaje tras varios turnos
  it("conserva la bienvenida como primer mensaje tras varios turnos", async () => {
    mockedAsk.mockResolvedValueOnce("Respuesta 1").mockResolvedValueOnce("Respuesta 2");
    render(<AssistantChat />);

    ask("Pregunta 1");
    await screen.findByText("Respuesta 1");
    ask("Pregunta 2");
    await screen.findByText("Respuesta 2");

    const log = screen.getByRole("log");
    expect(log.firstElementChild).toHaveTextContent(WELCOME);
  });

  // Seccion #310: un unico campo de entrada en pantalla
  it("muestra exactamente un campo de texto", () => {
    render(<AssistantChat />);

    expect(screen.getAllByRole("textbox")).toHaveLength(1);
  });

  // Seccion #310: placeholder del campo de entrada
  it("usa el placeholder 'Escribe tu pregunta...' en el campo", () => {
    render(<AssistantChat />);

    expect(screen.getByPlaceholderText("Escribe tu pregunta...")).toBe(getInput());
  });

  // Seccion #310: Enter sin Shift envia la pregunta
  it("envia la pregunta al pulsar Enter sin Shift", async () => {
    mockedAsk.mockResolvedValue("Respuesta por teclado");
    render(<AssistantChat />);

    fireEvent.change(getInput(), { target: { value: "Pregunta por teclado" } });
    fireEvent.keyDown(getInput(), { key: "Enter", code: "Enter" });

    expect(mockedAsk).toHaveBeenCalledWith("Pregunta por teclado", []);
    expect(await screen.findByText("Respuesta por teclado")).toBeInTheDocument();
  });

  // Seccion #310: Shift+Enter no envia la pregunta
  it("no envia la pregunta al pulsar Shift+Enter", () => {
    render(<AssistantChat />);

    fireEvent.change(getInput(), { target: { value: "Pregunta con salto" } });
    fireEvent.keyDown(getInput(), { key: "Enter", code: "Enter", shiftKey: true });

    expect(mockedAsk).not.toHaveBeenCalled();
  });

  // Seccion #310: historial como log accesible con burbujas diferenciadas por rol
  it("muestra el historial en un log con burbujas marcadas por rol", async () => {
    mockedAsk.mockResolvedValue("Respuesta del asistente");
    render(<AssistantChat />);

    ask("Pregunta del usuario");
    await screen.findByText("Respuesta del asistente");

    const log = screen.getByRole("log");
    expect(within(log).getByText("Pregunta del usuario").closest("[data-role]")).toHaveAttribute(
      "data-role",
      "user",
    );
    expect(
      within(log).getByText("Respuesta del asistente").closest("[data-role]"),
    ).toHaveAttribute("data-role", "assistant");
  });

  // Seccion #310: el contenedor raiz se marca para el tutorial
  it("el contenedor raiz lleva data-tutorial='assistant-chat'", () => {
    const { container } = render(<AssistantChat />);

    expect(container.firstElementChild).toHaveAttribute("data-tutorial", "assistant-chat");
  });
});

type ViewportListener = (event?: unknown) => void;

interface FakeVisualViewport {
  height: number;
  offsetTop: number;
  addEventListener: ReturnType<typeof vi.fn>;
  removeEventListener: ReturnType<typeof vi.fn>;
  emit: (type: "resize" | "scroll") => void;
}

const createFakeVisualViewport = (height: number, offsetTop = 0): FakeVisualViewport => {
  const listeners = new Map<string, Set<ViewportListener>>();
  return {
    height,
    offsetTop,
    addEventListener: vi.fn((type: string, listener: ViewportListener) => {
      if (!listeners.has(type)) listeners.set(type, new Set());
      listeners.get(type)!.add(listener);
    }),
    removeEventListener: vi.fn((type: string, listener: ViewportListener) => {
      listeners.get(type)?.delete(listener);
    }),
    emit: (type) => {
      listeners.get(type)?.forEach((listener) => listener({ type }));
    },
  };
};

describe("AssistantChat con teclado virtual (#337)", () => {
  const originalVisualViewport = window.visualViewport;
  const originalInnerHeight = window.innerHeight;
  let vv: FakeVisualViewport;

  beforeEach(() => {
    vi.clearAllMocks();
    Object.defineProperty(window, "innerHeight", { configurable: true, writable: true, value: 800 });
    vv = createFakeVisualViewport(800, 0);
    Object.defineProperty(window, "visualViewport", { configurable: true, writable: true, value: vv });
  });

  afterEach(() => {
    Object.defineProperty(window, "visualViewport", {
      configurable: true,
      writable: true,
      value: originalVisualViewport,
    });
    Object.defineProperty(window, "innerHeight", {
      configurable: true,
      writable: true,
      value: originalInnerHeight,
    });
  });

  it("ocupa el espacio flexible sin calculo fijo de 12rem y mantiene el form fijo abajo", () => {
    const { container } = render(<AssistantChat />);

    const root = container.firstElementChild as HTMLElement;
    expect(root).toHaveClass("flex-1", "min-h-0");
    expect(root.className).not.toContain("12rem");
    expect(root.style.height).not.toContain("12rem");

    const log = screen.getByRole("log");
    expect(log).toHaveClass("min-h-0", "flex-1", "overflow-y-auto", "overscroll-contain");

    const form = getInput().closest("form");
    expect(form).not.toBeNull();
    expect(form).toHaveClass("shrink-0");
  });

  it("al abrirse el teclado marca data-keyboard-open y lleva el historial al final", () => {
    const { container } = render(<AssistantChat />);

    const log = screen.getByRole("log");
    const logScrollTo = vi.fn();
    log.scrollTo = logScrollTo;

    act(() => {
      vv.height = 420;
      vv.offsetTop = 20;
      vv.emit("resize");
    });

    expect(container.firstElementChild).toHaveAttribute("data-keyboard-open", "true");
    expect(logScrollTo).toHaveBeenCalled();
  });

  it("en PWA iOS detecta el teclado, mantiene el form como ultimo hijo shrink-0 y limpia al cerrar (#366)", () => {
    Object.defineProperty(window, "innerHeight", { configurable: true, writable: true, value: 844 });
    vv.height = 844;
    const { container } = render(<AssistantChat />);
    const root = container.firstElementChild as HTMLElement;

    const log = screen.getByRole("log");
    const logScrollTo = vi.fn();
    log.scrollTo = logScrollTo;

    act(() => {
      Object.defineProperty(window, "innerHeight", { configurable: true, writable: true, value: 480 });
      vv.height = 480;
      vv.emit("resize");
    });

    expect(root).toHaveAttribute("data-keyboard-open", "true");
    expect(logScrollTo).toHaveBeenCalled();

    const form = getInput().closest("form") as HTMLElement;
    expect(root.lastElementChild).toBe(form);
    expect(form).toHaveClass("shrink-0");
    expect(form.className).not.toContain("fixed");
    expect(form.className).not.toContain("sticky");

    act(() => {
      Object.defineProperty(window, "innerHeight", { configurable: true, writable: true, value: 844 });
      vv.height = 844;
      vv.emit("resize");
    });

    expect(root).not.toHaveAttribute("data-keyboard-open");
  });
});

// Issue #559: en movil los controles tactiles del asistente cumplen el area minima de 44px.
describe("AssistantChat: areas tactiles en movil (#559)", () => {
  const EXAMPLES = ["¿Cómo registro una jornada?", "¿Cómo cambio de empresa?", "¿Dónde veo mis turnos?"];

  // Issue #559: los botones de ejemplo tienen min-h-11.
  it.each(EXAMPLES)("el boton de ejemplo '%s' tiene min-h-11", (example) => {
    render(<AssistantChat />);

    expect(screen.getByRole("button", { name: example })).toHaveClass("min-h-11");
  });

  // Issue #559: el campo de texto tiene min-h-11.
  it("el textarea 'Pregunta' tiene min-h-11", () => {
    render(<AssistantChat />);

    expect(getInput()).toHaveClass("min-h-11");
  });

  // Issue #559: el boton Enviar tiene min-h-11 y min-w-11.
  it("el boton Enviar tiene min-h-11 y min-w-11", () => {
    render(<AssistantChat />);

    expect(getSend()).toHaveClass("min-h-11", "min-w-11");
  });
});
