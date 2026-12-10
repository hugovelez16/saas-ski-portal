import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { GoogleIcon } from "@/components/auth/google-icon";

// Issue #320: icono de Google (G multicolor) decorativo junto al texto "Continuar con Google"
describe("GoogleIcon", () => {
  // Issue #320: el icono es decorativo, por eso se oculta a lectores de pantalla
  it("renderiza un svg decorativo con aria-hidden y data-testid", () => {
    const { container } = render(<GoogleIcon />);

    const svg = container.querySelector("svg");
    expect(svg).not.toBeNull();
    expect(svg).toHaveAttribute("aria-hidden", "true");
    expect(screen.getByTestId("google-icon")).toBe(svg);
  });

  // Issue #320: el componente acepta className para ajustar el tamano desde el boton
  it("aplica el className recibido al svg", () => {
    render(<GoogleIcon className="h-5 w-5 shrink-0" />);

    const svg = screen.getByTestId("google-icon");
    expect(svg).toHaveClass("h-5", "w-5", "shrink-0");
  });
});
