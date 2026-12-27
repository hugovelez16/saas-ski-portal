// Issue #614: el punto de "novedades nuevas" solo se renderiza cuando hay novedades sin ver
// y su texto accesible es "hay novedades nuevas".

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";

const mocks = vi.hoisted(() => ({
    hayNovedadesNuevas: false,
}));

vi.mock("@/context/NovedadesContext", () => ({
    useNovedades: () => ({ abrirNovedades: vi.fn(), hayNovedadesNuevas: mocks.hayNovedadesNuevas }),
}));

import { NovedadesPunto } from "@/components/novedades-punto";

describe("NovedadesPunto", () => {
    beforeEach(() => {
        mocks.hayNovedadesNuevas = false;
    });

    // Issue #614: con novedades sin ver, el punto expone el texto accesible "hay novedades nuevas".
    it("renderiza el texto accesible 'hay novedades nuevas' cuando hay novedades nuevas", () => {
        mocks.hayNovedadesNuevas = true;

        render(<NovedadesPunto />);

        const punto = screen.getByTestId("novedades-punto");
        expect(punto).toBeInTheDocument();
        expect(screen.getByText("hay novedades nuevas")).toHaveClass("sr-only");
    });

    // Issue #614: sin novedades nuevas no se renderiza nada.
    it("no renderiza nada cuando no hay novedades nuevas", () => {
        mocks.hayNovedadesNuevas = false;

        const { container } = render(<NovedadesPunto />);

        expect(screen.queryByTestId("novedades-punto")).not.toBeInTheDocument();
        expect(screen.queryByText("hay novedades nuevas")).not.toBeInTheDocument();
        expect(container).toBeEmptyDOMElement();
    });
});
