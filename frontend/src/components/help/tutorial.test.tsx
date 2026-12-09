import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, act } from "@testing-library/react";
import { TutorialProvider, useTutorial } from "@/components/help/tutorial";
import { hasSeenTutorial, markTutorialSeen } from "@/lib/help";

let mockUser: Record<string, unknown> | null = null;
let mockMobile = false;

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: mockUser }),
}));

vi.mock("@/hooks/use-mobile-layout", () => ({
  useMobileLayout: () => mockMobile,
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
}));

function StartButton() {
  const { start } = useTutorial();
  return (
    <button type="button" onClick={start}>
      Iniciar
    </button>
  );
}

function renderProvider() {
  return render(
    <TutorialProvider>
      <StartButton />
    </TutorialProvider>,
  );
}

const DIALOG = { name: "Tutorial de bienvenida" };

describe("TutorialProvider", () => {
  beforeEach(() => {
    window.localStorage.clear();
    mockMobile = false;
    mockUser = {
      id: crypto.randomUUID(),
      activeRole: "worker",
      mustChangePassword: false,
    };
  });

  it("se autoarranca para un usuario que no lo ha visto", () => {
    renderProvider();
    expect(screen.getByRole("dialog", DIALOG)).toBeInTheDocument();
    // #310: el recorrido del worker tiene 6 pasos (se anade el paso del asistente)
    expect(screen.getByText("Paso 1 de 6")).toBeInTheDocument();
  });

  it("no se autoarranca si ya esta visto", () => {
    markTutorialSeen(mockUser!.id as string);
    renderProvider();
    expect(screen.queryByRole("dialog", DIALOG)).not.toBeInTheDocument();
  });

  it("no se autoarranca con mustChangePassword", () => {
    mockUser = { ...mockUser, mustChangePassword: true };
    renderProvider();
    expect(screen.queryByRole("dialog", DIALOG)).not.toBeInTheDocument();
  });

  it("solo se autoarranca una vez por usuario", () => {
    renderProvider();
    fireEvent.click(screen.getByRole("button", { name: "Saltar tutorial" }));
    expect(screen.queryByRole("dialog", DIALOG)).not.toBeInTheDocument();
  });

  it("start() lo abre aunque este visto", () => {
    markTutorialSeen(mockUser!.id as string);
    renderProvider();
    expect(screen.queryByRole("dialog", DIALOG)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Iniciar" }));
    expect(screen.getByRole("dialog", DIALOG)).toBeInTheDocument();
  });

  it("Saltar tutorial lo cierra y lo marca como visto", () => {
    renderProvider();
    fireEvent.click(screen.getByRole("button", { name: "Saltar tutorial" }));

    expect(screen.queryByRole("dialog", DIALOG)).not.toBeInTheDocument();
    expect(hasSeenTutorial(mockUser!.id as string)).toBe(true);
  });

  it("Escape lo cierra y lo marca como visto", () => {
    renderProvider();
    act(() => {
      fireEvent.keyDown(document, { key: "Escape" });
    });

    expect(screen.queryByRole("dialog", DIALOG)).not.toBeInTheDocument();
    expect(hasSeenTutorial(mockUser!.id as string)).toBe(true);
  });

  it("Tab hace un bucle dentro de la tarjeta", () => {
    renderProvider();
    const next = screen.getByRole("button", { name: "Siguiente" });
    const skip = screen.getByRole("button", { name: "Saltar tutorial" });
    expect(next).toHaveFocus();

    fireEvent.keyDown(document, { key: "Tab" });
    expect(skip).toHaveFocus();

    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });
    expect(next).toHaveFocus();
  });

  it("al cerrar devuelve el foco al elemento previo", () => {
    markTutorialSeen(mockUser!.id as string);
    renderProvider();
    const trigger = screen.getByRole("button", { name: "Iniciar" });
    trigger.focus();
    fireEvent.click(trigger);
    fireEvent.click(screen.getByRole("button", { name: "Saltar tutorial" }));

    expect(trigger).toHaveFocus();
  });

  // Issue #327: con useMobileLayout=true, TutorialProvider muestra los pasos moviles.
  it("con useMobileLayout=true muestra los pasos de barra inferior y menu Mas", () => {
    mockMobile = true;
    renderProvider();

    expect(screen.getByRole("dialog", DIALOG)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    expect(screen.getByText("Barra inferior")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    expect(screen.getByText("Menú Más")).toBeInTheDocument();
  });
});
