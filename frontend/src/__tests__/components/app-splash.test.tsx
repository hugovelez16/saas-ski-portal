import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { AppSplash } from "@/components/app-splash";

describe("AppSplash (issue #436)", () => {
    it("expone un estado de carga accesible con el texto Cargando", () => {
        // Issue #436: la pantalla de carga anuncia role="status" con texto accesible "Cargando"
        render(<AppSplash />);

        const status = screen.getByRole("status");
        expect(status).toHaveTextContent("Cargando");
        expect(screen.getByText("Cargando")).toHaveClass("sr-only");
    });

    it("ocupa la pantalla con el fondo de la app", () => {
        // Issue #436: fondo bg-slate-50 a pantalla completa (h-dvh o min-h-screen) para no parpadear
        const { container } = render(<AppSplash />);

        const root = container.firstElementChild as HTMLElement;
        expect(root).not.toBeNull();
        expect(root).toHaveClass("bg-slate-50");
        expect(root.className).toMatch(/\b(h-dvh|min-h-screen)\b/);
        expect(root).toContainElement(screen.getByRole("status"));
    });

    it("no muestra el texto Loading...", () => {
        // Issue #436: el texto en ingles del layout se sustituye por el splash
        const { container } = render(<AppSplash />);

        expect(screen.queryByText(/loading/i)).toBeNull();
        expect(container.textContent ?? "").not.toMatch(/Loading/);
    });
});
