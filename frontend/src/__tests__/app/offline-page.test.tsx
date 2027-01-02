import { describe, it, expect, afterEach } from "vitest";
import { render, screen, cleanup } from "@testing-library/react";

// #764: pagina de respaldo que el service worker sirve cuando no hay red para navegar.
import OfflinePage from "@/app/offline/page";

afterEach(() => {
  cleanup();
});

describe("pagina /offline (#764)", () => {
  it("muestra el titulo Sin conexion", () => {
    render(<OfflinePage />);

    expect(screen.getByRole("heading", { name: "Sin conexión" })).toBeInTheDocument();
  });

  it("ofrece un enlace Reintentar con href vacio para recargar la pagina actual", () => {
    render(<OfflinePage />);

    // Con href vacio testing-library no asigna el rol link: se busca por texto.
    const enlace = screen.getByText("Reintentar").closest("a");
    expect(enlace).toHaveAttribute("href", "");
  });
});
