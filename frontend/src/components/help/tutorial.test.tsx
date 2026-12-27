import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, act } from "@testing-library/react";
import { TutorialProvider, useTutorial } from "@/components/help/tutorial";
import {
  hasSeenTutorial,
  markTutorialSeen,
  hasSeenInstallGuide,
  markInstallGuideSeen,
  INSTALL_IPHONE_STEP_ID,
  getTutorialSteps,
  type HelpRole,
} from "@/lib/help";

let mockUser: Record<string, unknown> | null = null;
let mockMobile = false;
let mockPushEnv: {
  platform: "ios-safari" | "ios-other-browser" | "android" | "desktop";
  installed: boolean;
  permission: "default" | "granted" | "denied" | "unsupported";
} = { platform: "desktop", installed: false, permission: "unsupported" };

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: mockUser }),
}));

vi.mock("@/hooks/use-mobile-layout", () => ({
  useMobileLayout: () => mockMobile,
}));

vi.mock("@/lib/push-platform", () => ({
  detectPushEnvironment: () => mockPushEnv,
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
}));

function StartButton() {
  const { start, startAtStep } = useTutorial();
  return (
    <>
      <button type="button" onClick={start}>
        Iniciar
      </button>
      <button type="button" onClick={() => startAtStep(INSTALL_IPHONE_STEP_ID)}>
        Abrir instalacion
      </button>
    </>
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
    mockPushEnv = { platform: "desktop", installed: false, permission: "unsupported" };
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

  // R-ACC-107: en suplantacion el flag no rige; el tutorial se comporta como sin el flag.
  it("con mustChangePassword e isImpersonated se autoarranca como si no hubiera flag", () => {
    mockUser = { ...mockUser, mustChangePassword: true, isImpersonated: true };
    renderProvider();
    expect(screen.getByRole("dialog", DIALOG)).toBeInTheDocument();
    expect(screen.getByText("Paso 1 de 6")).toBeInTheDocument();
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

  it("en ios-safari no instalado incluye el paso de instalacion y marca ambos vistos al cerrar", () => {
    mockMobile = true;
    mockPushEnv = { platform: "ios-safari", installed: false, permission: "default" };
    renderProvider();

    expect(screen.getByText("Paso 1 de 7")).toBeInTheDocument();
    for (let i = 0; i < 5; i++) {
      fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    }
    expect(screen.getByText("Paso 6 de 7")).toBeInTheDocument();
    expect(screen.getByText("Instala la aplicación en tu iPhone")).toBeInTheDocument();
    expect(screen.getByText(/Compartir/)).toBeInTheDocument();
    expect(screen.getByText(/Añadir a pantalla de inicio/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    expect(screen.getByText("Paso 7 de 7")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Finalizar" }));

    expect(hasSeenTutorial(mockUser!.id as string)).toBe(true);
    expect(hasSeenInstallGuide(mockUser!.id as string)).toBe(true);
  });

  it("en ios-other-browser no instalado muestra el aviso para abrir en Safari", () => {
    mockMobile = true;
    mockPushEnv = { platform: "ios-other-browser", installed: false, permission: "unsupported" };
    renderProvider();

    for (let i = 0; i < 5; i++) {
      fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    }
    expect(screen.getByText("Abre esta página en Safari")).toBeInTheDocument();
  });

  it("en ios-safari instalado o android mantiene 6 pasos y no marca visto el aviso", () => {
    mockMobile = true;
    mockPushEnv = { platform: "ios-safari", installed: true, permission: "default" };
    renderProvider();

    expect(screen.getByText("Paso 1 de 6")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Saltar tutorial" }));
    expect(hasSeenInstallGuide(mockUser!.id as string)).toBe(false);

    window.localStorage.clear();
    mockPushEnv = { platform: "android", installed: false, permission: "default" };
    mockUser = { ...mockUser, id: crypto.randomUUID() };
    renderProvider();

    expect(screen.getByText("Paso 1 de 6")).toBeInTheDocument();
  });

  it("usuario que ya vio el tutorial antiguo en ios-safari no instalado lo ve una vez posicionado en el paso", () => {
    mockMobile = true;
    mockPushEnv = { platform: "ios-safari", installed: false, permission: "default" };
    markTutorialSeen(mockUser!.id as string);
    renderProvider();

    expect(screen.getByRole("dialog", DIALOG)).toBeInTheDocument();
    expect(screen.getByText("Paso 6 de 7")).toBeInTheDocument();
    expect(screen.getByText("Instala la aplicación en tu iPhone")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Anterior" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Siguiente" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Saltar tutorial" })).toBeInTheDocument();

    act(() => {
      fireEvent.keyDown(document, { key: "Escape" });
    });
    expect(screen.queryByRole("dialog", DIALOG)).not.toBeInTheDocument();
    expect(hasSeenInstallGuide(mockUser!.id as string)).toBe(true);
  });

  it("usuario que ya vio el tutorial antiguo en ios-other-browser no instalado arranca en el paso de Safari", () => {
    mockMobile = true;
    mockPushEnv = { platform: "ios-other-browser", installed: false, permission: "unsupported" };
    markTutorialSeen(mockUser!.id as string);
    renderProvider();

    expect(screen.getByRole("dialog", DIALOG)).toBeInTheDocument();
    expect(screen.getByText("Abre esta página en Safari")).toBeInTheDocument();
  });

  it("no se autoarranca si ya vio el tutorial y el aviso de instalacion", () => {
    mockMobile = true;
    mockPushEnv = { platform: "ios-safari", installed: false, permission: "default" };
    markTutorialSeen(mockUser!.id as string);
    markInstallGuideSeen(mockUser!.id as string);
    renderProvider();

    expect(screen.queryByRole("dialog", DIALOG)).not.toBeInTheDocument();
  });

  it("startAtStep abre el tutorial directamente en el paso de instalacion", () => {
    mockMobile = true;
    mockPushEnv = { platform: "ios-safari", installed: false, permission: "default" };
    markTutorialSeen(mockUser!.id as string);
    markInstallGuideSeen(mockUser!.id as string);
    renderProvider();

    fireEvent.click(screen.getByRole("button", { name: "Abrir instalacion" }));

    expect(screen.getByRole("dialog", DIALOG)).toBeInTheDocument();
    expect(screen.getByText("Paso 6 de 7")).toBeInTheDocument();
    expect(screen.getByText("Instala la aplicación en tu iPhone")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Anterior" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Siguiente" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Saltar tutorial" })).toBeInTheDocument();
  });

  it("no autoarranca el aviso de instalacion si mustChangePassword es true", () => {
    mockMobile = true;
    mockPushEnv = { platform: "ios-safari", installed: false, permission: "default" };
    markTutorialSeen(mockUser!.id as string);
    mockUser = { ...mockUser, mustChangePassword: true };
    renderProvider();

    expect(screen.queryByRole("dialog", DIALOG)).not.toBeInTheDocument();
  });

  // Issue #447: en modo "ver como" (isReadOnlyView) no hay arranque automatico ni se marca nada como visto.
  describe("modo solo lectura (isReadOnlyView, #447)", () => {
    it("con isReadOnlyView no se autoarranca el tutorial de un usuario que no lo ha visto", () => {
      mockUser = { ...mockUser, isReadOnlyView: true };
      renderProvider();

      expect(screen.queryByRole("dialog", DIALOG)).not.toBeInTheDocument();
    });

    it("con isReadOnlyView no se autoarranca la guia de instalacion en iOS", () => {
      mockMobile = true;
      mockPushEnv = { platform: "ios-safari", installed: false, permission: "default" };
      markTutorialSeen(mockUser!.id as string);
      mockUser = { ...mockUser, isReadOnlyView: true };
      renderProvider();

      expect(screen.queryByRole("dialog", DIALOG)).not.toBeInTheDocument();
      expect(screen.queryByText("Instala la aplicación en tu iPhone")).not.toBeInTheDocument();
    });

    it("con isReadOnlyView no marca el tutorial ni la guia de instalacion como vistos", () => {
      mockMobile = true;
      mockPushEnv = { platform: "ios-safari", installed: false, permission: "default" };
      mockUser = { ...mockUser, isReadOnlyView: true };
      renderProvider();

      expect(hasSeenTutorial(mockUser!.id as string)).toBe(false);
      expect(hasSeenInstallGuide(mockUser!.id as string)).toBe(false);
    });

    it("al salir del modo solo lectura se autoarranca el tutorial pendiente", () => {
      mockUser = { ...mockUser, isReadOnlyView: true };
      const { rerender } = renderProvider();
      expect(screen.queryByRole("dialog", DIALOG)).not.toBeInTheDocument();

      mockUser = { ...mockUser, isReadOnlyView: false };
      rerender(
        <TutorialProvider>
          <StartButton />
        </TutorialProvider>,
      );

      expect(screen.getByRole("dialog", DIALOG)).toBeInTheDocument();
      expect(screen.getByText("Paso 1 de 6")).toBeInTheDocument();
    });

    it("start() sigue abriendo el tutorial manualmente con isReadOnlyView", () => {
      // Visto de antemano para aislar start(): el autoarranque no debe interferir.
      markTutorialSeen(mockUser!.id as string);
      mockUser = { ...mockUser, isReadOnlyView: true };
      renderProvider();
      expect(screen.queryByRole("dialog", DIALOG)).not.toBeInTheDocument();

      fireEvent.click(screen.getByRole("button", { name: "Iniciar" }));
      expect(screen.getByRole("dialog", DIALOG)).toBeInTheDocument();
    });
  });
});

// Issue #543: el tutorial documenta los trabajos propios (cambio de contexto y renombrado).
function findStep(role: HelpRole, mobile: boolean, id: string): string {
  const step = getTutorialSteps(role, mobile).find((s) => s.id === id);
  if (!step) throw new Error(`Falta el paso "${id}" (rol ${role}, movil ${mobile})`);
  return step.description;
}

describe("contenido del tutorial sobre trabajos propios (#543)", () => {
  // R-543-01: escritorio, paso "context" de worker y manager.
  for (const role of ["worker", "manager"] as const) {
    it(`escritorio (${role}): el paso context documenta el cambio de contexto y el renombrado de trabajos propios`, () => {
      const description = findStep(role, false, "context");
      expect(description).toContain("Cambiar de empresa");
      expect(description).toContain("empresa propia");
      expect(description).toMatch(/renombr/i);
    });
  }

  // R-543-02: movil, paso "more" de worker y manager; sin referencias a panel lateral.
  for (const role of ["worker", "manager"] as const) {
    it(`movil (${role}): el paso more documenta el cambio de contexto y el renombrado, sin hablar de panel lateral`, () => {
      const description = findStep(role, true, "more");
      expect(description).toContain("Cambiar de empresa");
      expect(description).toContain("empresa propia");
      expect(description).toMatch(/renombr/i);
      expect(description).not.toMatch(/lateral|sidebar|panel/i);
    });
  }

  // R-543-03: admin no gestiona trabajos propios; ningun paso lo menciona (escritorio y movil).
  it.each([false, true])("admin (movil=%s): ningun paso menciona trabajos propios", (mobile) => {
    const steps = getTutorialSteps("admin", mobile);
    for (const step of steps) {
      expect(step.description, `paso ${step.id}`).not.toContain("empresa propia");
    }
  });
});
