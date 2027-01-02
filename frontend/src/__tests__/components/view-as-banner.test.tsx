import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ViewAsBanner } from "@/components/view-as-banner";

const stopImpersonation = vi.fn();
let mockUser: Record<string, unknown> | null = null;

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: mockUser, stopImpersonation }),
}));

describe("ViewAsBanner", () => {
  beforeEach(() => {
    stopImpersonation.mockReset();
    mockUser = null;
  });

  it("no se renderiza sin modo de solo lectura", () => {
    mockUser = { id: "u", isReadOnlyView: false, activeCompanyId: "c1" };

    const { container } = render(<ViewAsBanner />);

    expect(container).toBeEmptyDOMElement();
  });

  it("no se renderiza con solo lectura si no hay suplantacion", () => {
    mockUser = { id: "u", isReadOnlyView: true, isImpersonated: false, activeCompanyId: "c1" };

    const { container } = render(<ViewAsBanner />);

    expect(container).toBeEmptyDOMElement();
  });

  it("no se renderiza sin usuario", () => {
    const { container } = render(<ViewAsBanner />);

    expect(container).toBeEmptyDOMElement();
  });

  it("muestra el banner de suplantacion y llama a stopImpersonation al salir", () => {
    // R-ACC-68: banner visible durante la suplantacion con usuario suplantado y salida.
    mockUser = {
      id: "worker-1",
      firstName: "Ana",
      email: "ana@vesotel.com",
      isImpersonated: true,
      isReadOnlyView: true,
      activeCompanyId: "c1",
    };

    render(<ViewAsBanner />);
    expect(screen.getByText("Suplantando a Ana (solo lectura)")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Finalizar suplantación" }));

    expect(stopImpersonation).toHaveBeenCalledTimes(1);
  });
});
