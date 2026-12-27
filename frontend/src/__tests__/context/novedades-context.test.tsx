// Issue #614: estado compartido de "novedades vistas" y dialogo unico de novedades.
// El contexto guarda en localStorage la version vista al abrir las novedades y
// expone hayNovedadesNuevas a todos sus consumidores.

import React from "react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NovedadesProvider, NOVEDADES_VISTA_KEY, useNovedades } from "@/context/NovedadesContext";
import { NovedadesPunto } from "@/components/novedades-punto";

function mockMatchMedia(matches: boolean) {
    vi.stubGlobal(
        "matchMedia",
        vi.fn().mockImplementation((query: string) => ({
            matches,
            media: query,
            addEventListener: vi.fn(),
            removeEventListener: vi.fn(),
        })),
    );
}

// Consumidor de prueba: boton para abrir y estado visible de hayNovedadesNuevas.
function Consumidor({ id }: { id: string }) {
    const { abrirNovedades, hayNovedadesNuevas } = useNovedades();
    return (
        <div>
            <button type="button" onClick={abrirNovedades}>
                Abrir desde {id}
            </button>
            <span data-testid={`estado-${id}`}>{hayNovedadesNuevas ? "nuevas" : "vistas"}</span>
        </div>
    );
}

beforeEach(() => {
    localStorage.clear();
    mockMatchMedia(false);
});

afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    localStorage.clear();
});

describe("NovedadesContext: marca como vistas", () => {
    // Issue #614: al abrir las novedades se guarda la version actual y el punto desaparece en todos los consumidores.
    it("al abrir guarda la version en localStorage y el punto desaparece en dos consumidores a la vez", async () => {
        render(
            <NovedadesProvider versionActual="1.5.0">
                <Consumidor id="a" />
                <NovedadesPunto />
                <NovedadesPunto />
            </NovedadesProvider>,
        );

        await waitFor(() => expect(screen.getAllByTestId("novedades-punto")).toHaveLength(2));

        fireEvent.click(screen.getByRole("button", { name: "Abrir desde a" }));

        expect(localStorage.getItem(NOVEDADES_VISTA_KEY)).toBe("1.5.0");
        expect(screen.queryAllByTestId("novedades-punto")).toHaveLength(0);
        expect(screen.getByTestId("estado-a")).toHaveTextContent("vistas");
    });

    // Issue #614: al abrir se muestra el dialogo "Novedades" una sola vez aunque haya varios consumidores.
    it("el dialogo de novedades aparece una sola vez al abrir desde un consumidor", async () => {
        render(
            <NovedadesProvider versionActual="1.5.0">
                <Consumidor id="a" />
                <Consumidor id="b" />
            </NovedadesProvider>,
        );

        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: "Abrir desde a" }));

        expect(screen.getAllByRole("dialog")).toHaveLength(1);
        expect(screen.getByRole("heading", { name: "Novedades" })).toBeInTheDocument();
    });
});

describe("NovedadesContext: hayNovedadesNuevas", () => {
    // Issue #614: con una version guardada distinta de la actual hay novedades nuevas.
    it("es true cuando la version guardada difiere de versionActual", async () => {
        localStorage.setItem(NOVEDADES_VISTA_KEY, "1.4.0");

        render(
            <NovedadesProvider versionActual="1.5.0">
                <Consumidor id="a" />
            </NovedadesProvider>,
        );

        await waitFor(() => expect(screen.getByTestId("estado-a")).toHaveTextContent("nuevas"));
    });

    // Issue #614: sin clave guardada (primera visita) hay novedades nuevas.
    it("es true cuando la clave no esta guardada", async () => {
        render(
            <NovedadesProvider versionActual="1.5.0">
                <Consumidor id="a" />
            </NovedadesProvider>,
        );

        await waitFor(() => expect(screen.getByTestId("estado-a")).toHaveTextContent("nuevas"));
    });

    // Issue #614: si la version guardada coincide con la actual no hay novedades nuevas.
    it("es false cuando la version guardada coincide con versionActual", async () => {
        localStorage.setItem(NOVEDADES_VISTA_KEY, "1.5.0");

        render(
            <NovedadesProvider versionActual="1.5.0">
                <Consumidor id="a" />
            </NovedadesProvider>,
        );

        await waitFor(() => expect(screen.getByTestId("estado-a")).toHaveTextContent("vistas"));
    });

    // Issue #614: en desarrollo (version "dev") nunca se marcan novedades nuevas.
    it("es false con versionActual 'dev' aunque la clave no este guardada", async () => {
        render(
            <NovedadesProvider versionActual="dev">
                <Consumidor id="a" />
            </NovedadesProvider>,
        );

        await waitFor(() => expect(screen.getByTestId("estado-a")).toHaveTextContent("vistas"));
        expect(localStorage.getItem(NOVEDADES_VISTA_KEY)).toBeNull();
    });

    // Issue #614: si localStorage no es legible no falla y no se muestra el punto.
    it("es false y no falla si localStorage.getItem lanza", async () => {
        vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
            throw new Error("x");
        });

        render(
            <NovedadesProvider versionActual="1.5.0">
                <Consumidor id="a" />
                <NovedadesPunto />
            </NovedadesProvider>,
        );

        await waitFor(() => expect(screen.getByTestId("estado-a")).toHaveTextContent("vistas"));
        expect(screen.queryByTestId("novedades-punto")).not.toBeInTheDocument();
    });

    // Issue #614: si localStorage.setItem lanza, abrir las novedades no falla.
    it("abrirNovedades no falla si localStorage.setItem lanza y el dialogo se abre", async () => {
        vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
            throw new Error("x");
        });

        render(
            <NovedadesProvider versionActual="1.5.0">
                <Consumidor id="a" />
            </NovedadesProvider>,
        );

        expect(() => {
            fireEvent.click(screen.getByRole("button", { name: "Abrir desde a" }));
        }).not.toThrow();

        expect(screen.getByRole("dialog")).toBeInTheDocument();
    });
});

describe("useNovedades fuera del provider", () => {
    // Issue #614: fuera del provider abrirNovedades no hace nada y no hay novedades nuevas.
    it("abrirNovedades no hace nada y hayNovedadesNuevas es false", () => {
        render(<Consumidor id="suelto" />);

        expect(() => {
            fireEvent.click(screen.getByRole("button", { name: "Abrir desde suelto" }));
        }).not.toThrow();

        expect(screen.getByTestId("estado-suelto")).toHaveTextContent("vistas");
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
});
