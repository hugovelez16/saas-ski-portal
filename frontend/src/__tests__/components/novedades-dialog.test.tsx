import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { NovedadesDialog } from "@/components/novedades-dialog";
import { NovedadesProvider, useNovedades } from "@/context/NovedadesContext";
import { compararVersiones, NOVEDADES, ordenarNovedades, type Novedad } from "@/content/novedades";

const DESORDENADAS: Novedad[] = [
    { version: "1.2.0", fecha: "2026-12-25", puntos: ["Frase de la 1.2.0."] },
    { version: "1.10.0", fecha: "2027-01-10", puntos: ["Frase de la 1.10.0."] },
    { version: "1.3.1", fecha: "2026-12-26", puntos: ["Frase de la 1.3.1."] },
];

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

beforeEach(() => {
    mockMatchMedia(false);
});

afterEach(() => {
    vi.unstubAllGlobals();
});

describe("contenido de novedades", () => {
    it("ordena las versiones de la mas reciente a la mas antigua, comparando por numero", () => {
        const versiones = ordenarNovedades(DESORDENADAS).map((n) => n.version);

        expect(versiones).toEqual(["1.10.0", "1.3.1", "1.2.0"]);
    });

    it("no modifica el array original al ordenar", () => {
        ordenarNovedades(DESORDENADAS);

        expect(DESORDENADAS.map((n) => n.version)).toEqual(["1.2.0", "1.10.0", "1.3.1"]);
    });

    it("compara versiones ignorando prefijo v y sufijo dev", () => {
        expect(compararVersiones("v1.3.0-dev.2", "1.3.0")).toBe(0);
        expect(compararVersiones("1.4.0", "1.3.9")).toBeGreaterThan(0);
    });

    it("el contenido inicial cumple 1 a 5 frases por version y sin emojis", () => {
        expect(NOVEDADES.length).toBeGreaterThan(0);
        for (const novedad of NOVEDADES) {
            expect(novedad.puntos.length).toBeGreaterThanOrEqual(1);
            expect(novedad.puntos.length).toBeLessThanOrEqual(5);
            expect(novedad.fecha).toMatch(/^\d{4}-\d{2}-\d{2}$/);
            for (const punto of novedad.puntos) {
                expect(punto).not.toMatch(/\p{Extended_Pictographic}/u);
            }
        }
    });
});

describe("NovedadesDialog", () => {
    it("lista las versiones ordenadas de mas reciente a mas antigua", () => {
        render(<NovedadesDialog open onOpenChange={() => {}} novedades={DESORDENADAS} />);

        const versiones = screen.getAllByTestId("novedad-version").map((el) => within(el).getByRole("heading").textContent);

        expect(versiones.map((v) => v?.replace("Tu versión", "").trim())).toEqual(["v1.10.0", "v1.3.1", "v1.2.0"]);
        expect(screen.getByText("Frase de la 1.3.1.")).toBeInTheDocument();
    });

    it("no falla si la version actual no tiene entrada y muestra las ultimas", () => {
        render(<NovedadesDialog open onOpenChange={() => {}} versionActual="9.9.9" novedades={DESORDENADAS} />);

        expect(screen.getByRole("dialog")).toBeInTheDocument();
        expect(screen.getAllByTestId("novedad-version")).toHaveLength(3);
        expect(screen.queryByText("Tu versión")).not.toBeInTheDocument();
    });

    it("resalta la entrada de la version actual", () => {
        render(<NovedadesDialog open onOpenChange={() => {}} versionActual="1.3.1" novedades={DESORDENADAS} />);

        expect(screen.getAllByText("Tu versión")).toHaveLength(1);
    });

    it("muestra un mensaje si no hay novedades", () => {
        render(<NovedadesDialog open onOpenChange={() => {}} novedades={[]} />);

        expect(screen.getByText("Todavía no hay novedades que mostrar.")).toBeInTheDocument();
    });

    it("usa dialogo en escritorio y hoja inferior en movil", () => {
        const { unmount } = render(<NovedadesDialog open onOpenChange={() => {}} novedades={DESORDENADAS} />);
        expect(screen.getByRole("dialog").className).not.toMatch(/inset-x-0/);
        unmount();

        mockMatchMedia(true);
        render(<NovedadesDialog open onOpenChange={() => {}} novedades={DESORDENADAS} />);
        expect(screen.getByRole("dialog").className).toMatch(/bottom-0|inset-x-0/);
    });
});

// #643: la version ya no abre las novedades; el disparador de prueba es un boton del consumidor.
function DisparadorNovedades() {
    const { abrirNovedades } = useNovedades();
    return (
        <button type="button" onClick={abrirNovedades}>
            Abrir novedades
        </button>
    );
}

describe("NovedadesProvider con disparador", () => {
    it("no muestra las novedades hasta pulsar el disparador", () => {
        render(
            <NovedadesProvider>
                <DisparadorNovedades />
            </NovedadesProvider>,
        );

        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("abre las novedades al pulsar y las cierra con la X", () => {
        render(
            <NovedadesProvider>
                <DisparadorNovedades />
            </NovedadesProvider>,
        );

        fireEvent.click(screen.getByRole("button", { name: "Abrir novedades" }));
        expect(screen.getByRole("dialog", { name: "Novedades" })).toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: "Cerrar" }));
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("se cierra con Escape", () => {
        render(
            <NovedadesProvider>
                <DisparadorNovedades />
            </NovedadesProvider>,
        );

        fireEvent.click(screen.getByRole("button", { name: "Abrir novedades" }));
        expect(screen.getByRole("dialog")).toBeInTheDocument();

        fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
});
