// Tests del boton flotante de ayuda (#310). El panel de ayuda enlaza al
// asistente de ayuda en /help, salvo cuando ya estamos en /help.

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { HelpButton } from "@/components/help/help-button";

let mockPathname = "/dashboard";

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

vi.mock("@/hooks/use-mobile-layout", () => ({
  useMobileLayout: () => false,
}));

const OPEN_BUTTON = { name: "Ayuda de esta página" };
const ASK_LINK = { name: "Preguntar al asistente" };

describe("HelpButton: enlace al asistente de ayuda (#310)", () => {
  beforeEach(() => {
    mockPathname = "/dashboard";
  });

  // Seccion #310: el panel contiene el enlace al asistente y el boton de tutorial
  it("al abrir el panel muestra el enlace 'Preguntar al asistente' hacia /help y 'Ver tutorial'", async () => {
    render(<HelpButton />);

    fireEvent.click(screen.getByRole("button", OPEN_BUTTON));

    expect(await screen.findByRole("link", ASK_LINK)).toHaveAttribute("href", "/help");
    expect(screen.getByRole("button", { name: "Ver tutorial" })).toBeInTheDocument();
  });

  // Seccion #310: dentro de /help no se ofrece el enlace al mismo asistente
  it("en /help el panel no muestra el enlace 'Preguntar al asistente'", async () => {
    mockPathname = "/help";
    render(<HelpButton />);

    fireEvent.click(screen.getByRole("button", OPEN_BUTTON));

    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(screen.queryByRole("link", ASK_LINK)).toBeNull();
  });
});

// Issue #327: con una hoja o dialogo abierto (p. ej. la hoja "Más") el boton flotante
// no debe competir con el dialogo: se oculta mientras haya un [role="dialog"][data-state="open"].
describe("HelpButton: ocultacion mientras hay un dialogo abierto (#327)", () => {
  const HELP_BUTTON_SELECTOR = '[data-tutorial="help-button"]';
  let dialog: HTMLDivElement | null = null;

  beforeEach(() => {
    mockPathname = "/dashboard";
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
    render(<HelpButton />);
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
    render(<HelpButton />);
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
    render(<HelpButton />);
    const button = document.querySelector(HELP_BUTTON_SELECTOR) as HTMLElement;

    appendDialog("closed");
    await new Promise((resolve) => setTimeout(resolve, 20));

    expect(button).not.toHaveAttribute("aria-hidden", "true");
    expect(button).not.toHaveClass("invisible");
    expect(screen.getByRole("button", OPEN_BUTTON)).toBeInTheDocument();
  });

  // Issue #327: tambien se oculta cuando hay un alertdialog abierto.
  it("oculta el boton flotante cuando hay un alertdialog abierto", async () => {
    render(<HelpButton />);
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
    render(<HelpButton />);

    fireEvent.click(screen.getByRole("button", OPEN_BUTTON));

    const askLink = await screen.findByRole("link", ASK_LINK);
    const tutorialButton = screen.getByRole("button", { name: "Ver tutorial" });
    const container = tutorialButton.parentElement;

    expect(container).not.toBeNull();
    expect(askLink.parentElement).toBe(container);
    expect(container).toHaveClass("flex", "flex-col", "gap-3", "pt-4");
  });

  it("en /help el contenedor de botones solo contiene 'Ver tutorial' y conserva la separacion", async () => {
    mockPathname = "/help";
    render(<HelpButton />);

    fireEvent.click(screen.getByRole("button", OPEN_BUTTON));

    const tutorialButton = await screen.findByRole("button", { name: "Ver tutorial" });
    const container = tutorialButton.parentElement;

    expect(container).not.toBeNull();
    expect(container).toHaveClass("flex", "flex-col", "gap-3", "pt-4");
    expect(container?.children).toHaveLength(1);
    expect(container).toContainElement(tutorialButton);
    expect(screen.queryByRole("link", ASK_LINK)).toBeNull();
  });
});
