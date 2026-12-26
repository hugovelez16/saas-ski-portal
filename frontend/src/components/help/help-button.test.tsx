// Tests del boton flotante de ayuda (#310). El panel de ayuda enlaza al
// asistente de ayuda en /help, salvo cuando ya estamos en /help.

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { HelpButton } from "@/components/help/help-button";
import { WHATSAPP_NUMBER } from "@/lib/landing-contact";

let mockPathname = "/dashboard";
let mockMobileLayout = false;

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({
    user: {
      id: "worker-id",
      email: "ana@vesotel.com",
      firstName: "Ana",
      role: "user",
      isPlatformAdmin: false,
      activeRole: "worker",
      activeCompanyId: "company-id",
    },
    loading: false,
    logout: () => undefined,
  }),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => mockPathname,
}));

// Issue #497: HelpButton consulta las empresas del usuario para el enlace de WhatsApp.
vi.mock("@/lib/api/companies", () => ({
  getMyCompanies: vi.fn(async () => []),
}));

vi.mock("@/hooks/use-mobile-layout", () => ({
  useMobileLayout: () => mockMobileLayout,
}));

const OPEN_BUTTON = { name: "Ayuda de esta página" };
const ASK_LINK = { name: "Preguntar al asistente" };

// Issue #497: el render necesita QueryClientProvider porque el hook usa useQuery.
function renderHelpButton() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <HelpButton />
    </QueryClientProvider>,
  );
}

describe("HelpButton: enlace al asistente de ayuda (#310)", () => {
  beforeEach(() => {
    mockPathname = "/dashboard";
    mockMobileLayout = false;
  });

  // Seccion #310: el panel contiene el enlace al asistente y el boton de tutorial
  it("al abrir el panel muestra el enlace 'Preguntar al asistente' hacia /help y 'Ver tutorial'", async () => {
    renderHelpButton();

    fireEvent.click(screen.getByRole("button", OPEN_BUTTON));

    expect(await screen.findByRole("link", ASK_LINK)).toHaveAttribute("href", "/help");
    expect(screen.getByRole("button", { name: "Ver tutorial" })).toBeInTheDocument();
  });

  // Seccion #310: dentro de /help no se ofrece el enlace al mismo asistente
  it("en /help el panel no muestra el enlace 'Preguntar al asistente'", async () => {
    mockPathname = "/help";
    renderHelpButton();

    fireEvent.click(screen.getByRole("button", OPEN_BUTTON));

    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(screen.queryByRole("link", ASK_LINK)).toBeNull();
  });
});

// Issue #327: con una hoja o dialogo abierto (p. ej. la hoja "Más") el boton flotante
// no debe competir con el dialogo: se oculta mientras haya un [role="dialog"][data-state="open"].
// Issue #559: en movil el boton ya no se oculta con dialogos (ver bloque #559 de movil); estos tests son de escritorio.
describe("HelpButton: ocultacion mientras hay un dialogo abierto (#327, escritorio)", () => {
  const HELP_BUTTON_SELECTOR = '[data-tutorial="help-button"]';
  let dialog: HTMLDivElement | null = null;

  beforeEach(() => {
    mockPathname = "/dashboard";
    mockMobileLayout = false;
  });

  afterEach(() => {
    dialog?.remove();
    dialog = null;
  });

  function appendDialog(state: "open" | "closed", role: "dialog" | "alertdialog" = "dialog") {
    const element = document.createElement("div");
    element.setAttribute("role", role);
    element.setAttribute("data-state", state);
    document.body.appendChild(element);
    dialog = element;
    return element;
  }

  // Issue #327: un dialogo abierto oculta el boton flotante a la tecnologia de apoyo.
  it("oculta el boton flotante con aria-hidden, tabIndex -1 y clase invisible mientras hay un dialogo abierto", async () => {
    renderHelpButton();
    const button = document.querySelector(HELP_BUTTON_SELECTOR) as HTMLElement;
    expect(button).not.toBeNull();

    appendDialog("open");

    await waitFor(() => expect(button).toHaveAttribute("aria-hidden", "true"));
    expect(button).toHaveAttribute("tabindex", "-1");
    expect(button).toHaveClass("invisible");
    expect(screen.queryByRole("button", OPEN_BUTTON)).toBeNull();
  });

  // Issue #327: al cerrarse el dialogo (retirado del DOM) el boton vuelve a ser accesible.
  it("vuelve a ser accesible cuando el dialogo abierto se retira del DOM", async () => {
    renderHelpButton();
    const button = document.querySelector(HELP_BUTTON_SELECTOR) as HTMLElement;

    const element = appendDialog("open");
    await waitFor(() => expect(screen.queryByRole("button", OPEN_BUTTON)).toBeNull());

    element.remove();
    dialog = null;

    await waitFor(() => expect(screen.getByRole("button", OPEN_BUTTON)).toBeInTheDocument());
    expect(button).not.toHaveAttribute("aria-hidden", "true");
    expect(button).not.toHaveClass("invisible");
  });

  // Issue #327: un dialogo cerrado (data-state="closed") no oculta el boton.
  it("un dialogo con data-state closed no oculta el boton flotante", async () => {
    renderHelpButton();
    const button = document.querySelector(HELP_BUTTON_SELECTOR) as HTMLElement;

    appendDialog("closed");
    await new Promise((resolve) => setTimeout(resolve, 20));

    expect(button).not.toHaveAttribute("aria-hidden", "true");
    expect(button).not.toHaveClass("invisible");
    expect(screen.getByRole("button", OPEN_BUTTON)).toBeInTheDocument();
  });

  // Issue #327: tambien se oculta cuando hay un alertdialog abierto.
  it("oculta el boton flotante cuando hay un alertdialog abierto", async () => {
    renderHelpButton();
    const button = document.querySelector(HELP_BUTTON_SELECTOR) as HTMLElement;

    appendDialog("open", "alertdialog");

    await waitFor(() => expect(button).toHaveAttribute("aria-hidden", "true"));
    expect(button).toHaveAttribute("tabindex", "-1");
    expect(button).toHaveClass("invisible");
    expect(screen.queryByRole("button", OPEN_BUTTON)).toBeNull();
  });
});

// Issue #369: los botones del panel de ayuda se agrupan en un contenedor
// vertical separado del texto superior y con espacio entre si.
describe("HelpButton: separacion de botones en el panel de ayuda (#369)", () => {
  beforeEach(() => {
    mockPathname = "/dashboard";
  });

  it("los botones 'Preguntar al asistente' y 'Ver tutorial' comparten un contenedor con clases de separacion", async () => {
    renderHelpButton();

    fireEvent.click(screen.getByRole("button", OPEN_BUTTON));

    const askLink = await screen.findByRole("link", ASK_LINK);
    const tutorialButton = screen.getByRole("button", { name: "Ver tutorial" });
    const container = tutorialButton.parentElement;

    expect(container).not.toBeNull();
    expect(askLink.parentElement).toBe(container);
    expect(container).toHaveClass("flex", "flex-col", "gap-3", "pt-4");
  });

  it("en /help el contenedor de botones contiene 'Ver tutorial' y el enlace de WhatsApp y conserva la separacion", async () => {
    mockPathname = "/help";
    renderHelpButton();

    fireEvent.click(screen.getByRole("button", OPEN_BUTTON));

    const tutorialButton = await screen.findByRole("button", { name: "Ver tutorial" });
    const container = tutorialButton.parentElement;

    expect(container).not.toBeNull();
    expect(container).toHaveClass("flex", "flex-col", "gap-3", "pt-4");
    expect(container?.children).toHaveLength(2);
    expect(container).toContainElement(tutorialButton);
    expect(screen.queryByRole("link", ASK_LINK)).toBeNull();
  });
});

// Issue #497: el panel de ayuda ofrece un acceso a WhatsApp de soporte con el nombre del usuario.
describe("HelpButton: acceso WhatsApp de soporte (#497)", () => {
  beforeEach(() => {
    mockPathname = "/dashboard";
    mockMobileLayout = false;
  });

  it("el panel muestra 'Escribir por WhatsApp' con href wa.me, target, rel y clase ph-no-capture", async () => {
    renderHelpButton();

    fireEvent.click(screen.getByRole("button", OPEN_BUTTON));

    const link = await screen.findByRole("link", { name: "Escribir por WhatsApp" });
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(link).toHaveClass("ph-no-capture");
    // Usuario de prueba sin apellido ni empresas cargadas: el mensaje solo lleva el nombre.
    const message = "Hola, necesito ayuda con Vesotel Jornadas. Soy Ana.";
    await waitFor(() =>
      expect(link).toHaveAttribute(
        "href",
        `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(message)}`,
      ),
    );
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

// Issue #366: con el teclado abierto en movil el boton flotante se oculta para no solaparse.
describe("HelpButton en movil: no usa posicion flotante ni se oculta con teclado (#366, sustituido por #559)", () => {
  const HELP_BUTTON_SELECTOR = '[data-tutorial="help-button"]';
  const originalVisualViewport = window.visualViewport;
  const originalInnerHeight = window.innerHeight;
  let vv: FakeVisualViewport;

  beforeEach(() => {
    mockPathname = "/help";
    mockMobileLayout = true;
    Object.defineProperty(window, "innerHeight", { configurable: true, writable: true, value: 844 });
    vv = createFakeVisualViewport(844, 0);
    Object.defineProperty(window, "visualViewport", { configurable: true, writable: true, value: vv });
  });

  afterEach(() => {
    mockMobileLayout = false;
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

  // Issue #559: en movil el boton vive en la cabecera y no se oculta con el teclado virtual (incluido PWA iOS).
  it("en movil y /help no se oculta con el teclado abierto ni al cerrarse", () => {
    renderHelpButton();
    const button = document.querySelector(HELP_BUTTON_SELECTOR) as HTMLElement;
    expect(screen.getByRole("button", OPEN_BUTTON)).toBeInTheDocument();

    act(() => {
      Object.defineProperty(window, "innerHeight", { configurable: true, writable: true, value: 480 });
      vv.height = 480;
      vv.emit("resize");
    });

    expect(button).not.toHaveAttribute("aria-hidden", "true");
    expect(button).not.toHaveAttribute("tabindex", "-1");
    expect(button).not.toHaveClass("invisible");
    expect(button).not.toHaveClass("pointer-events-none");
    expect(screen.getByRole("button", OPEN_BUTTON)).toBeInTheDocument();

    act(() => {
      Object.defineProperty(window, "innerHeight", { configurable: true, writable: true, value: 844 });
      vv.height = 844;
      vv.emit("resize");
    });

    expect(button).not.toHaveAttribute("aria-hidden", "true");
    expect(button).not.toHaveClass("invisible");
    expect(screen.getByRole("button", OPEN_BUTTON)).toBeInTheDocument();
  });

  // Issue #366 (escritorio): el teclado virtual no oculta el boton flotante de escritorio.
  it("en escritorio no se oculta cuando se reduce visualViewport", () => {
    mockMobileLayout = false;
    renderHelpButton();
    const button = document.querySelector(HELP_BUTTON_SELECTOR) as HTMLElement;

    act(() => {
      vv.height = 480;
      vv.emit("resize");
    });

    expect(button).not.toHaveAttribute("aria-hidden", "true");
    expect(button).not.toHaveClass("invisible");
    expect(screen.getByRole("button", OPEN_BUTTON)).toBeInTheDocument();
  });
});

// Issue #559: en movil el boton de ayuda se dibuja en linea (sin fixed) para vivir en la cabecera,
// junto al enlace al asistente de ayuda, y ambos cumplen el area tactil minima.
describe("HelpButton en movil: en linea en la cabecera (#559)", () => {
  const HELP_BUTTON_SELECTOR = '[data-tutorial="help-button"]';
  const ASSISTANT_LINK = { name: "Asistente de ayuda" };
  let dialog: HTMLDivElement | null = null;

  beforeEach(() => {
    mockPathname = "/dashboard";
    mockMobileLayout = true;
  });

  afterEach(() => {
    dialog?.remove();
    dialog = null;
    mockMobileLayout = false;
  });

  // Issue #559: el boton no usa posicion fija y cumple el area tactil minima de 44px.
  it("el boton de ayuda se dibuja en linea, sin clase fixed, con min-h-11 y min-w-11", () => {
    renderHelpButton();

    const button = screen.getByRole("button", OPEN_BUTTON);
    expect(button).toHaveAttribute("data-tutorial", "help-button");
    expect(button).not.toHaveClass("fixed");
    expect(button).toHaveClass("min-h-11", "min-w-11");
  });

  // Issue #559: el enlace al asistente aparece en movil hacia /help con area tactil minima de 44px.
  it("muestra el enlace 'Asistente de ayuda' hacia /help con min-h-11 y min-w-11", () => {
    renderHelpButton();

    const link = screen.getByRole("link", ASSISTANT_LINK);
    expect(link).toHaveAttribute("href", "/help");
    expect(link).toHaveClass("min-h-11", "min-w-11");
  });

  // Issue #559: dentro de /help (y sus subrutas) no se ofrece el enlace al mismo asistente.
  it.each(["/help", "/help/nueva"])("en %s no muestra el enlace 'Asistente de ayuda'", (path) => {
    mockPathname = path;
    renderHelpButton();

    expect(screen.queryByRole("link", ASSISTANT_LINK)).toBeNull();
  });

  // Issue #559: el boton sigue abriendo la hoja de ayuda de la pagina actual.
  it("el boton sigue abriendo la hoja de ayuda de la pagina actual", async () => {
    renderHelpButton();

    fireEvent.click(screen.getByRole("button", OPEN_BUTTON));

    expect(await screen.findByRole("link", ASK_LINK)).toHaveAttribute("href", "/help");
  });

  // Issue #559: con otro dialogo abierto el boton de ayuda en movil sigue visible y accesible.
  it("con otro dialogo abierto sigue accesible y sin aria-hidden", async () => {
    renderHelpButton();
    const button = document.querySelector(HELP_BUTTON_SELECTOR) as HTMLElement;

    dialog = document.createElement("div");
    dialog.setAttribute("role", "dialog");
    dialog.setAttribute("data-state", "open");
    document.body.appendChild(dialog);
    await new Promise((resolve) => setTimeout(resolve, 20));

    expect(button).not.toHaveAttribute("aria-hidden", "true");
    expect(button).not.toHaveClass("invisible");
    expect(screen.getByRole("button", OPEN_BUTTON)).toBeInTheDocument();
  });
});

// Issue #559: en escritorio el boton sigue flotante y no ofrece el enlace al asistente.
describe("HelpButton en escritorio: sin cambios por #559", () => {
  const HELP_BUTTON_SELECTOR = '[data-tutorial="help-button"]';

  beforeEach(() => {
    mockPathname = "/dashboard";
    mockMobileLayout = false;
  });

  // Issue #559: el boton de escritorio conserva la posicion flotante fija y no muestra el enlace al asistente.
  it("el boton es flotante (fixed) y no muestra el enlace 'Asistente de ayuda'", () => {
    renderHelpButton();

    const button = document.querySelector(HELP_BUTTON_SELECTOR) as HTMLElement;
    expect(button).toHaveClass("fixed");
    expect(screen.queryByRole("link", { name: "Asistente de ayuda" })).toBeNull();
  });
});
