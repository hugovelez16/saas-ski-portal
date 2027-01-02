import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, act, cleanup } from "@testing-library/react";

// #764: aviso no intrusivo mientras el navegador no tiene conexion. Se muestra al recibir
// `offline` o al montar sin conexion, y desaparece al recibir `online`.
import { OfflineBanner } from "@/components/offline-banner";

function simularConexion(conectado: boolean) {
  return vi.spyOn(navigator, "onLine", "get").mockReturnValue(conectado);
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("OfflineBanner (#764)", () => {
  it("no pinta nada mientras hay conexion", () => {
    simularConexion(true);

    render(<OfflineBanner />);

    expect(screen.queryByRole("status")).toBeNull();
  });

  it("aparece con el texto Sin conexion al disparar offline y desaparece al disparar online", () => {
    const onLine = simularConexion(true);
    render(<OfflineBanner />);

    onLine.mockReturnValue(false);
    act(() => {
      window.dispatchEvent(new Event("offline"));
    });

    const aviso = screen.getByRole("status");
    expect(aviso).toHaveTextContent("Sin conexión");

    onLine.mockReturnValue(true);
    act(() => {
      window.dispatchEvent(new Event("online"));
    });

    expect(screen.queryByRole("status")).toBeNull();
  });

  it("aparece al montar ya sin conexion", () => {
    simularConexion(false);

    render(<OfflineBanner />);

    expect(screen.getByRole("status")).toHaveTextContent("Sin conexión");
  });
});
