// Tests del boton flotante de ayuda (#310). El panel de ayuda enlaza al
// asistente de ayuda en /help, salvo cuando ya estamos en /help.

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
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
