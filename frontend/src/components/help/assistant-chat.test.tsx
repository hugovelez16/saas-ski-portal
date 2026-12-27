import { describe, it, expect, vi, beforeAll, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, act, within, cleanup } from "@testing-library/react";
import { askAssistant, ASSISTANT_MAX_HISTORY } from "@/lib/api/v2/assistant";
import { AssistantChat, ASSISTANT_NAME } from "@/components/help/assistant-chat";

vi.mock("@/lib/api/v2/assistant", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/v2/assistant")>();
  return {
    ...actual,
    askAssistant: vi.fn(),
  };
});

// Issue #622: el chat lee el usuario de sesion para decidir si persiste la conversacion.
const USUARIO_PRUEBA: Record<string, string> = { id: "u1", activeCompanyId: "c1", activeRole: "worker" };
const authState = vi.hoisted(() => ({
  user: null as Record<string, string> | null,
}));

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: authState.user }),
}));

// Issue #621: el dispositivo lo decide useMobileLayout y el enlace de WhatsApp sale del hook de soporte.
const hooks = vi.hoisted(() => ({
  mobile: false,
  whatsappUrl: `https://wa.me/${crypto.randomUUID()}`,
}));

vi.mock("@/hooks/use-mobile-layout", () => ({
  useMobileLayout: () => hooks.mobile,
}));

vi.mock("@/hooks/use-support-whatsapp-url", () => ({
  useSupportWhatsAppUrl: () => hooks.whatsappUrl,
}));

const mockedAsk = vi.mocked(askAssistant);
type AskReply = Awaited<ReturnType<typeof askAssistant>>;
// Respuesta del cliente de API (#621): texto y marca needsHuman.
const respuesta = (answer: string, needsHuman = false): AskReply => ({ answer, needsHuman });

// Issue #622: cada test arranca sin conversacion guardada y con sesion activa.
beforeEach(() => {
  sessionStorage.clear();
  mockedAsk.mockReset();
  authState.user = { ...USUARIO_PRUEBA };
});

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

  // Seccion #254 y #622: el limite de 2000 caracteres se muestra con contador, no con maxlength
  it("muestra textarea 'Pregunta' sin atributo maxlength y boton Enviar deshabilitado si esta vacio", () => {
    render(<AssistantChat />);

    expect(getInput()).not.toHaveAttribute("maxlength");
    expect(getSend()).toBeDisabled();

    fireEvent.change(getInput(), { target: { value: "Hola" } });
    expect(getSend()).toBeEnabled();
  });

  // Seccion #254: al enviar se muestra la pregunta del usuario y la respuesta como texto
  it("muestra la pregunta del usuario y luego la respuesta del asistente", async () => {
    mockedAsk.mockResolvedValue(respuesta("Pulsa Nuevo parte en el calendario"));
    render(<AssistantChat />);

    ask("Como creo un parte?");

    expect(await screen.findByText("Pulsa Nuevo parte en el calendario")).toBeInTheDocument();
    expect(screen.getByText("Como creo un parte?")).toBeInTheDocument();
    expect(mockedAsk).toHaveBeenCalledWith("Como creo un parte?", [], "desktop");
  });

  // Seccion #254: mientras carga se muestra 'Pensando...' y se bloquea el envio
  it("muestra 'Pensando...' y bloquea el envio mientras carga", async () => {
    let resolveAnswer: (value: AskReply) => void = () => undefined;
    mockedAsk.mockReturnValue(
      new Promise<AskReply>((resolve) => {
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
      resolveAnswer(respuesta("Respuesta tardia"));
    });
    await waitFor(() => expect(screen.queryByText("Pensando...")).not.toBeInTheDocument());
  });

  // Seccion #254: la respuesta se renderiza como texto plano, nunca como HTML
  it("renderiza la respuesta como texto literal, sin elementos script ni b en el DOM", async () => {
    mockedAsk.mockResolvedValue(respuesta("<script>alert(1)</script> y <b>x</b>"));
    const { container } = render(<AssistantChat />);

    ask("Pregunta con marcado");

    expect(await screen.findByText("<script>alert(1)</script> y <b>x</b>")).toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
  });

  // Seccion #254: el historial previo se envia sin la pregunta actual
  it("envia el historial de turnos previos y la pregunta nueva como question", async () => {
    mockedAsk.mockResolvedValueOnce(respuesta("Respuesta 1")).mockResolvedValueOnce(respuesta("Respuesta 2"));
    render(<AssistantChat />);

    ask("Pregunta 1");
    await screen.findByText("Respuesta 1");

    ask("Pregunta 2");
    await screen.findByText("Respuesta 2");

    expect(mockedAsk).toHaveBeenLastCalledWith("Pregunta 2", [
      { role: "user", content: "Pregunta 1" },
      { role: "assistant", content: "Respuesta 1" },
    ], "desktop");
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
    mockedAsk.mockRejectedValueOnce(new Error("network")).mockResolvedValueOnce(respuesta("Respuesta tras reintento"));
    render(<AssistantChat />);

    ask("Pregunta que falla");
    await screen.findByRole("alert");

    // El texto tambien vuelve al campo: la busqueda se acota a la conversacion.
    expect(within(screen.getByRole("log")).getByText("Pregunta que falla")).toBeInTheDocument();

    ask("Pregunta que falla");
    expect(await screen.findByText("Respuesta tras reintento")).toBeInTheDocument();
    // El turno fallido no es un intercambio completo: no entra en el historial
    expect(mockedAsk).toHaveBeenLastCalledWith("Pregunta que falla", [], "desktop");
  });

  // Seccion #310: textos de bienvenida y ejemplos de preguntas del asistente
  const WELCOME = "¿En qué puedo ayudarte?";
  const EXAMPLES = [
    "¿Cómo creo un turno?",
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
    mockedAsk.mockResolvedValue(respuesta("Respuesta de ejemplo"));
    render(<AssistantChat />);

    fireEvent.click(within(welcomeBubble()).getByRole("button", { name: example }));

    expect(mockedAsk).toHaveBeenCalledWith(example, [], "desktop");
    expect(await screen.findByText("Respuesta de ejemplo")).toBeInTheDocument();
  });

  // Seccion #310: la bienvenida sigue como primer mensaje tras varios turnos
  it("conserva la bienvenida como primer mensaje tras varios turnos", async () => {
    mockedAsk.mockResolvedValueOnce(respuesta("Respuesta 1")).mockResolvedValueOnce(respuesta("Respuesta 2"));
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
    mockedAsk.mockResolvedValue(respuesta("Respuesta por teclado"));
    render(<AssistantChat />);

    fireEvent.change(getInput(), { target: { value: "Pregunta por teclado" } });
    fireEvent.keyDown(getInput(), { key: "Enter", code: "Enter" });

    expect(mockedAsk).toHaveBeenCalledWith("Pregunta por teclado", [], "desktop");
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
    mockedAsk.mockResolvedValue(respuesta("Respuesta del asistente"));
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
  const EXAMPLES = ["¿Cómo creo un turno?", "¿Cómo cambio de empresa?", "¿Dónde veo mis turnos?"];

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

const EJEMPLO = "¿Cómo creo un turno?";

function getRetry() {
  return screen.getByRole("button", { name: "Reintentar" });
}

function getNewConversation() {
  return screen.getByRole("button", { name: "Nueva conversación" });
}

function escribir(texto: string) {
  fireEvent.change(getInput(), { target: { value: texto } });
}

// Devuelve los turnos de usuario del log cuyo texto coincide exactamente.
function turnosDeUsuario(texto: string): HTMLElement[] {
  const log = screen.getByRole("log");
  return Array.from(log.querySelectorAll<HTMLElement>('[data-role="user"]')).filter(
    (turno) => turno.textContent === texto,
  );
}

// Issue #622: reintento tras error, pregunta que se mantiene en el campo y en el log.
describe("AssistantChat: reintento y borrador (#622)", () => {
  // Issue #622: 429, 503, 504 y error de red conservan el texto y la pregunta fallida
  it.each([
    ["429", () => httpError(429, "30")],
    ["503", () => httpError(503)],
    ["504", () => httpError(504)],
    ["de red", () => new Error("network")],
  ])("ante error %s el campo conserva el texto y la pregunta sigue en el log", async (_nombre, crearError) => {
    mockedAsk.mockRejectedValue(crearError());
    render(<AssistantChat />);

    ask("Pregunta que falla");
    await screen.findByRole("alert");

    expect(getInput()).toHaveValue("Pregunta que falla");
    expect(within(screen.getByRole("log")).getByText("Pregunta que falla")).toBeInTheDocument();
    expect(getRetry()).toBeInTheDocument();
  });

  // Issue #622: Reintentar reenvia la pregunta con el historial de intercambios completos
  it("Reintentar reenvia la pregunta fallida; tras el exito aparece una vez, no se duplica y el campo queda vacio", async () => {
    mockedAsk
      .mockResolvedValueOnce(respuesta("Respuesta previa"))
      .mockRejectedValueOnce(httpError(504))
      .mockResolvedValueOnce(respuesta("Respuesta OK"))
      .mockResolvedValueOnce(respuesta("Respuesta siguiente"));
    render(<AssistantChat />);

    ask("Pregunta previa");
    await screen.findByText("Respuesta previa");
    ask("Pregunta que falla");
    await screen.findByRole("alert");

    fireEvent.click(getRetry());
    expect(await screen.findByText("Respuesta OK")).toBeInTheDocument();

    expect(mockedAsk).toHaveBeenLastCalledWith("Pregunta que falla", [
      { role: "user", content: "Pregunta previa" },
      { role: "assistant", content: "Respuesta previa" },
    ], "desktop");
    expect(turnosDeUsuario("Pregunta que falla")).toHaveLength(1);
    expect(getInput()).toHaveValue("");

    ask("Siguiente");
    await screen.findByText("Respuesta siguiente");
    expect(mockedAsk).toHaveBeenLastCalledWith("Siguiente", [
      { role: "user", content: "Pregunta previa" },
      { role: "assistant", content: "Respuesta previa" },
      { role: "user", content: "Pregunta que falla" },
      { role: "assistant", content: "Respuesta OK" },
    ], "desktop");
  });

  // Issue #622: un ejemplo que falla tambien se puede reintentar
  it("con un ejemplo que falla, Reintentar vuelve a enviarlo", async () => {
    mockedAsk.mockRejectedValueOnce(httpError(503)).mockResolvedValueOnce(respuesta("Respuesta del ejemplo"));
    render(<AssistantChat />);

    fireEvent.click(screen.getByRole("button", { name: EJEMPLO }));
    await screen.findByRole("alert");
    fireEvent.click(getRetry());

    expect(await screen.findByText("Respuesta del ejemplo")).toBeInTheDocument();
    expect(mockedAsk).toHaveBeenLastCalledWith(EJEMPLO, [], "desktop");
    expect(turnosDeUsuario(EJEMPLO)).toHaveLength(1);
  });
});

// Issue #622: boton Nueva conversacion, visible solo con mensajes.
describe("AssistantChat: nueva conversacion (#622)", () => {
  // Issue #622: al abrir el chat no hay boton Nueva conversacion
  it("no muestra 'Nueva conversacion' al abrir y sí cuando hay mensajes", async () => {
    mockedAsk.mockResolvedValue(respuesta("Respuesta"));
    render(<AssistantChat />);

    expect(screen.queryByRole("button", { name: "Nueva conversación" })).not.toBeInTheDocument();

    ask("Pregunta");
    await screen.findByText("Respuesta");
    expect(getNewConversation()).toBeInTheDocument();
  });

  // Issue #559 y #622: el boton Nueva conversacion cumple el area tactil minima
  it("el boton 'Nueva conversacion' tiene min-h-11", async () => {
    mockedAsk.mockResolvedValue(respuesta("Respuesta"));
    render(<AssistantChat />);

    ask("Pregunta");
    await screen.findByText("Respuesta");
    expect(getNewConversation()).toHaveClass("min-h-11");
  });

  // Issue #622: vacia historial y campo; tras vaciar, el historial enviado es vacio
  it("vacia el historial y el campo, y la siguiente pregunta se envia sin historial", async () => {
    mockedAsk.mockResolvedValueOnce(respuesta("Respuesta uno")).mockResolvedValueOnce(respuesta("Respuesta dos"));
    render(<AssistantChat />);

    ask("Pregunta uno");
    await screen.findByText("Respuesta uno");
    escribir("Borrador");

    fireEvent.click(getNewConversation());

    expect(turnosDeUsuario("Pregunta uno")).toHaveLength(0);
    expect(screen.queryByText("Respuesta uno")).not.toBeInTheDocument();
    expect(getInput()).toHaveValue("");
    expect(screen.queryByRole("button", { name: "Nueva conversación" })).not.toBeInTheDocument();

    ask("Pregunta dos");
    await screen.findByText("Respuesta dos");
    expect(mockedAsk).toHaveBeenLastCalledWith("Pregunta dos", [], "desktop");
  });

  // Issue #622: una respuesta que llega tras vaciar la conversacion no reaparece
  it("una respuesta tardia no reaparece tras 'Nueva conversacion'", async () => {
    let resolverRespuesta: (value: AskReply) => void = () => undefined;
    mockedAsk.mockReturnValueOnce(
      new Promise<AskReply>((resolve) => {
        resolverRespuesta = resolve;
      }),
    );
    render(<AssistantChat />);

    ask("Pregunta en curso");
    await screen.findByText("Pensando...");
    fireEvent.click(getNewConversation());

    await act(async () => {
      resolverRespuesta(respuesta("Respuesta tardia tras reinicio"));
    });

    expect(screen.queryByText("Respuesta tardia tras reinicio")).not.toBeInTheDocument();
    expect(turnosDeUsuario("Pregunta en curso")).toHaveLength(0);
    expect(screen.queryByText("Pensando...")).not.toBeInTheDocument();
  });
});

// Issue #622: persistencia en sessionStorage, solo con usuario de sesion.
describe("AssistantChat: persistencia en sessionStorage (#622)", () => {
  let storageKey = "";

  beforeAll(async () => {
    // Modulo nuevo de la implementacion. Especificador no literal: si no existe, solo fallan estos tests y no todo el fichero.
    const modulo: string = "@/lib/assistant-conversation";
    ({ ASSISTANT_STORAGE_KEY: storageKey } = await import(/* @vite-ignore */ modulo));
  });

  // Issue #622: historial y borrador se restauran al desmontar y volver a montar
  it("restaura historial y borrador al desmontar y volver a montar", async () => {
    mockedAsk.mockResolvedValue(respuesta("Respuesta guardada"));
    const { unmount } = render(<AssistantChat />);
    ask("Pregunta guardada");
    await screen.findByText("Respuesta guardada");
    escribir("Borrador pendiente");
    unmount();

    expect(sessionStorage.getItem(storageKey)).not.toBeNull();

    render(<AssistantChat />);
    expect(await screen.findByText("Respuesta guardada")).toBeInTheDocument();
    expect(within(screen.getByRole("log")).getByText("Pregunta guardada")).toBeInTheDocument();
    expect(getInput()).toHaveValue("Borrador pendiente");
  });

  // Issue #622: como maximo ASSISTANT_MAX_HISTORY mensajes guardados (los mas recientes)
  it("guarda como maximo ASSISTANT_MAX_HISTORY mensajes y restaura solo esos", async () => {
    const { unmount } = render(<AssistantChat />);
    for (let indice = 1; indice <= 6; indice++) {
      mockedAsk.mockResolvedValueOnce(respuesta(`Respuesta ${indice}`));
      ask(`Pregunta ${indice}`);
      await screen.findByText(`Respuesta ${indice}`);
    }
    unmount();

    render(<AssistantChat />);
    mockedAsk.mockResolvedValueOnce(respuesta("Respuesta nueva"));
    ask("Nueva");
    await screen.findByText("Respuesta nueva");

    const ultimos = Array.from({ length: ASSISTANT_MAX_HISTORY / 2 }, (_, i) => i + 2).flatMap((n) => [
      { role: "user", content: `Pregunta ${n}` },
      { role: "assistant", content: `Respuesta ${n}` },
    ]);
    expect(mockedAsk).toHaveBeenLastCalledWith("Nueva", ultimos, "desktop");
  });

  // Issue #622: sin usuario autenticado no se guarda ni se restaura nada
  it("no guarda ni restaura la conversacion sin usuario autenticado", async () => {
    authState.user = null;
    mockedAsk.mockResolvedValue(respuesta("Respuesta sin sesion"));
    const { unmount } = render(<AssistantChat />);
    ask("Pregunta sin sesion");
    await screen.findByText("Respuesta sin sesion");
    unmount();

    expect(sessionStorage.getItem(storageKey)).toBeNull();

    render(<AssistantChat />);
    expect(screen.queryByText("Respuesta sin sesion")).not.toBeInTheDocument();
  });

  // Issue #622: la conversacion solo se restaura para el mismo usuario, empresa y rol
  it.each([
    ["otro usuario", { id: "u2" }],
    ["otra empresa", { activeCompanyId: "c2" }],
    ["otro rol", { activeRole: "manager" }],
  ])("no restaura la conversacion si cambia %s", async (_nombre, cambio) => {
    mockedAsk.mockResolvedValue(respuesta("Respuesta de otro usuario"));
    const { unmount } = render(<AssistantChat />);
    ask("Pregunta de otro usuario");
    await screen.findByText("Respuesta de otro usuario");
    unmount();

    authState.user = { ...USUARIO_PRUEBA, ...cambio };
    render(<AssistantChat />);

    expect(screen.queryByText("Respuesta de otro usuario")).not.toBeInTheDocument();
    expect(screen.queryByText("Pregunta de otro usuario")).not.toBeInTheDocument();
  });

  // Issue #622: si se desmonta con una peticion en curso, la pregunta vuelve al campo
  it("al desmontar con una peticion en curso devuelve la pregunta al campo", () => {
    mockedAsk.mockReturnValue(new Promise<AskReply>(() => undefined));
    const { unmount } = render(<AssistantChat />);
    ask("Pregunta en vuelo");
    unmount();

    render(<AssistantChat />);
    expect(getInput()).toHaveValue("Pregunta en vuelo");
  });

  // Issue #622: Nueva conversacion tambien borra lo guardado
  it("'Nueva conversacion' borra la conversacion guardada", async () => {
    mockedAsk.mockResolvedValue(respuesta("Respuesta a borrar"));
    const { unmount } = render(<AssistantChat />);
    ask("Pregunta a borrar");
    await screen.findByText("Respuesta a borrar");
    fireEvent.click(getNewConversation());
    unmount();

    render(<AssistantChat />);
    expect(screen.queryByText("Respuesta a borrar")).not.toBeInTheDocument();
  });
});

// Issue #622: el scroll va al inicio de la respuesta si es mas alta que el log.
describe("AssistantChat: scroll a la respuesta (#622)", () => {
  const restauraciones: Array<() => void> = [];

  afterEach(() => {
    // Desmontar antes de restaurar: un efecto pendiente del chat no debe tocar scrollTop/scrollTo ya restaurados.
    cleanup();
    restauraciones.splice(0).reverse().forEach((restaurar) => restaurar());
  });

  function definirPropiedad(objeto: object, nombre: string, descriptor: PropertyDescriptor) {
    const original = Object.getOwnPropertyDescriptor(objeto, nombre);
    Object.defineProperty(objeto, nombre, { configurable: true, ...descriptor });
    restauraciones.push(() => {
      if (original) Object.defineProperty(objeto, nombre, original);
      else Reflect.deleteProperty(objeto, nombre);
    });
  }

  // Mide el log (300 px de alto, tope en 100 px) y la respuesta (top 450 px) y devuelve el mock de scrollTo.
  function prepararMedidas(alturaRespuesta: number) {
    const log = screen.getByRole("log");
    const scrollTo = vi.fn();
    definirPropiedad(HTMLElement.prototype, "scrollTo", { value: scrollTo, writable: true });
    definirPropiedad(HTMLElement.prototype, "clientHeight", {
      get(this: HTMLElement) {
        return this.getAttribute("role") === "log" ? 300 : 0;
      },
    });
    definirPropiedad(HTMLElement.prototype, "offsetHeight", {
      get(this: HTMLElement) {
        return this.getAttribute("data-role") === "assistant" ? alturaRespuesta : 0;
      },
    });
    definirPropiedad(HTMLElement.prototype, "getBoundingClientRect", {
      value: function (this: HTMLElement) {
        const top = this.getAttribute("role") === "log" ? 100 : 450;
        return { top, bottom: top, left: 0, right: 0, width: 0, height: 0, x: 0, y: top, toJSON: () => ({}) };
      },
    });
    let scrollTop = 1000;
    definirPropiedad(log, "scrollTop", {
      get: () => scrollTop,
      set: (valor: number) => {
        scrollTop = valor;
      },
    });
    definirPropiedad(log, "scrollHeight", { get: () => 2000 });
    return scrollTo;
  }

  // Devuelve la funcion que entrega la respuesta de askAssistant cuando el test la llama, para fijar el momento del efecto final.
  function respuestaDiferida() {
    let resolver!: (valor: AskReply) => void;
    mockedAsk.mockReturnValue(
      new Promise<AskReply>((resolve) => {
        resolver = resolve;
      }),
    );
    return (answer: string) => act(async () => resolver(respuesta(answer)));
  }

  // Issue #622: respuesta mas alta que el log -> top = scrollTop + top(respuesta) - top(log) = 1000 + 450 - 100
  it("con respuesta mas alta que el log desplaza al inicio de esa respuesta", async () => {
    const entregar = respuestaDiferida();
    render(<AssistantChat />);
    const scrollTo = prepararMedidas(500);

    ask("Pregunta larga");
    scrollTo.mockClear();
    await entregar("Respuesta larga");
    await screen.findByText("Respuesta larga");

    expect(scrollTo).toHaveBeenLastCalledWith(expect.objectContaining({ top: 1350 }));
  });

  // Issue #622: respuesta que cabe en el log -> top = scrollHeight
  it("con respuesta que cabe en el log desplaza al final del log", async () => {
    const entregar = respuestaDiferida();
    render(<AssistantChat />);
    const scrollTo = prepararMedidas(200);

    ask("Pregunta corta");
    scrollTo.mockClear();
    await entregar("Respuesta corta");
    await screen.findByText("Respuesta corta");

    expect(scrollTo).toHaveBeenLastCalledWith(expect.objectContaining({ top: 2000 }));
  });

  // Issue #622: sin scrollTo (jsdom) el chat asigna scrollTop directamente al final del log.
  it("sin scrollTo asigna scrollTop al final del log", async () => {
    mockedAsk.mockResolvedValue(respuesta("Respuesta sin scrollTo"));
    render(<AssistantChat />);
    prepararMedidas(200);
    definirPropiedad(HTMLElement.prototype, "scrollTo", { value: undefined, writable: true });

    ask("Pregunta sin scrollTo");
    await screen.findByText("Respuesta sin scrollTo");

    await waitFor(() => expect(screen.getByRole("log").scrollTop).toBe(2000));
  });
});

// Issue #622: mensajes de error por tiempo de espera.
describe("AssistantChat: tiempo de espera (#622)", () => {
  // Issue #622: sin respuesta a tiempo (ECONNABORTED) se avisa de la demora
  it("ante ECONNABORTED muestra el aviso de demora", async () => {
    mockedAsk.mockRejectedValue(
      Object.assign(new Error("timeout of 50000ms exceeded"), { code: "ECONNABORTED" }),
    );
    render(<AssistantChat />);

    ask("Pregunta lenta");
    const alerta = await screen.findByRole("alert");

    expect(alerta.textContent).toBe("La respuesta tarda demasiado, inténtalo de nuevo.");
  });

  // Issue #622: 504 del gateway se trata igual que la demora
  it("ante 504 muestra el aviso de demora", async () => {
    mockedAsk.mockRejectedValue(httpError(504));
    render(<AssistantChat />);

    ask("Pregunta lenta");
    const alerta = await screen.findByRole("alert");

    expect(alerta.textContent).toBe("La respuesta tarda demasiado, inténtalo de nuevo.");
  });
});

// Issue #622: contador de caracteres sobre el limite de 2000.
describe("AssistantChat: contador de caracteres (#622)", () => {
  // Issue #622: al quedar 200 caracteres o menos se muestra el contador
  it("muestra 'Quedan 200 caracteres' al quedar 200 disponibles", () => {
    render(<AssistantChat />);

    escribir("a".repeat(1800));

    expect(screen.getByText("Quedan 200 caracteres")).toBeInTheDocument();
  });

  // Issue #622: con 201 o mas caracteres disponibles no se muestra contador
  it("no muestra contador con 201 caracteres disponibles", () => {
    render(<AssistantChat />);

    escribir("a".repeat(1799));

    expect(screen.queryByText(/Quedan \d+ caracteres/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Sobran \d+ caracteres/)).not.toBeInTheDocument();
  });

  // Issue #622: exactamente 2000 caracteres se pueden enviar
  it("acepta exactamente 2000 caracteres y los envia", async () => {
    mockedAsk.mockResolvedValue(respuesta("Respuesta larga permitida"));
    render(<AssistantChat />);
    const pregunta = "a".repeat(2000);

    escribir(pregunta);
    expect(getSend()).toBeEnabled();
    fireEvent.click(getSend());

    expect(await screen.findByText("Respuesta larga permitida")).toBeInTheDocument();
    expect(mockedAsk).toHaveBeenCalledWith(pregunta, [], "desktop");
  });

  // Issue #622: sin maxlength, por encima de 2000 se muestra el exceso y se bloquea el envio
  it("por encima de 2000 muestra 'Sobran N caracteres', bloquea Enviar y Enter no envia", () => {
    render(<AssistantChat />);
    const pregunta = "a".repeat(2005);

    escribir(pregunta);

    expect(screen.getByText("Sobran 5 caracteres")).toBeInTheDocument();
    expect(getInput()).toHaveValue(pregunta);
    expect(getSend()).toBeDisabled();

    fireEvent.keyDown(getInput(), { key: "Enter", code: "Enter" });
    expect(mockedAsk).not.toHaveBeenCalled();
  });
});

// Issue #621: enlace "Escribir por WhatsApp" bajo las respuestas que necesitan una persona, y dispositivo al API.
describe("AssistantChat: respuestas claras y WhatsApp (#621)", () => {
  const NOMBRE_ENLACE = "Escribir por WhatsApp";

  beforeEach(() => {
    hooks.mobile = false;
  });

  // Comprueba que el enlace aparece despues del texto dado en el orden del documento ("debajo").
  function estaDebajo(texto: HTMLElement, enlace: HTMLElement): boolean {
    return (texto.compareDocumentPosition(enlace) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
  }

  it("no muestra el enlace de WhatsApp cuando needsHuman es false", async () => {
    mockedAsk.mockResolvedValue(respuesta("Pulsa Nuevo parte en el calendario", false));
    render(<AssistantChat />);

    ask("Como creo un parte?");

    await screen.findByText("Pulsa Nuevo parte en el calendario");
    expect(screen.queryByRole("link", { name: NOMBRE_ENLACE })).not.toBeInTheDocument();
  });

  it("muestra 'Escribir por WhatsApp' debajo de la respuesta cuando needsHuman es true", async () => {
    mockedAsk.mockResolvedValue(respuesta("Esto necesita una persona", true));
    render(<AssistantChat />);

    ask("Pregunta especifica");

    const texto = await screen.findByText("Esto necesita una persona");
    const enlace = screen.getByRole("link", { name: NOMBRE_ENLACE });
    expect(estaDebajo(texto, enlace)).toBe(true);
  });

  it("el enlace usa el href del hook de soporte, target _blank, rel seguro, ph-no-capture y min-h-11", async () => {
    mockedAsk.mockResolvedValue(respuesta("Esto necesita una persona", true));
    render(<AssistantChat />);

    ask("Pregunta especifica");

    const enlace = await screen.findByRole("link", { name: NOMBRE_ENLACE });
    expect(enlace).toHaveAttribute("href", hooks.whatsappUrl);
    expect(enlace).toHaveAttribute("target", "_blank");
    expect(enlace).toHaveAttribute("rel", "noopener noreferrer");
    expect(enlace).toHaveClass("ph-no-capture");
    expect(enlace).toHaveClass("min-h-11");
  });

  it("solo la respuesta con needsHuman true lleva enlace aunque haya varias respuestas", async () => {
    mockedAsk
      .mockResolvedValueOnce(respuesta("Respuesta con persona", true))
      .mockResolvedValueOnce(respuesta("Respuesta sin persona", false));
    render(<AssistantChat />);

    ask("Primera pregunta");
    await screen.findByText("Respuesta con persona");
    ask("Segunda pregunta");
    await screen.findByText("Respuesta sin persona");

    const enlaces = screen.getAllByRole("link", { name: NOMBRE_ENLACE });
    expect(enlaces).toHaveLength(1);
    expect(estaDebajo(screen.getByText("Respuesta con persona"), enlaces[0])).toBe(true);
  });

  it("no muestra el enlace en el saludo inicial ni en la pregunta del usuario", () => {
    render(<AssistantChat />);

    expect(screen.queryByRole("link", { name: NOMBRE_ENLACE })).not.toBeInTheDocument();
  });

  // Issue #621: el dispositivo lo decide useMobileLayout; el backend lo usa para el prompt
  it("envia device 'mobile' cuando el diseno es movil", async () => {
    hooks.mobile = true;
    mockedAsk.mockResolvedValue(respuesta("Respuesta movil"));
    render(<AssistantChat />);

    ask("Pregunta desde el movil");

    await screen.findByText("Respuesta movil");
    expect(mockedAsk).toHaveBeenCalledWith("Pregunta desde el movil", [], "mobile");
  });

  it("envia device 'desktop' cuando el diseno no es movil", async () => {
    hooks.mobile = false;
    mockedAsk.mockResolvedValue(respuesta("Respuesta escritorio"));
    render(<AssistantChat />);

    ask("Pregunta desde el escritorio");

    await screen.findByText("Respuesta escritorio");
    expect(mockedAsk).toHaveBeenCalledWith("Pregunta desde el escritorio", [], "desktop");
  });
});
