// Issue #532: la hoja inferior (side="bottom") se cierra deslizando hacia abajo.
// Los eventos se disparan de forma nativa; en jsdom event.timeStamp y los toques se
// fijan con Object.defineProperty para controlar distancia, velocidad y dedos.

import React from "react";
import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, act } from "@testing-library/react";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";

interface Punto {
    clientX: number;
    clientY: number;
}

type TipoToque = "touchstart" | "touchmove" | "touchend";

// Dispara un evento tactil nativo con la lista de dedos y el instante indicados.
// Como en el DOM real, touchend deja touches vacio y el ultimo punto en changedTouches.
function disparar(objetivo: Element, tipo: TipoToque, touches: Punto[], timeStamp: number, cambiados: Punto[] = touches) {
    const evento = new Event(tipo, { bubbles: true, cancelable: true });
    Object.defineProperty(evento, "touches", { value: touches });
    Object.defineProperty(evento, "changedTouches", { value: cambiados });
    Object.defineProperty(evento, "timeStamp", { value: timeStamp });
    act(() => {
        objetivo.dispatchEvent(evento);
    });
}

// Gesto de un dedo: inicio en startY, movimiento hasta endY a lo largo de `duracion` ms.
// Devuelve el instante final para encadenar pasos.
function gesto(
    objetivo: Element,
    { startX = 100, startY = 300, endX = 100, endY, duracion, t0 = 1000 }: {
        startX?: number;
        startY?: number;
        endX?: number;
        endY: number;
        duracion: number;
        t0?: number;
    },
) {
    disparar(objetivo, "touchstart", [{ clientX: startX, clientY: startY }], t0);
    disparar(objetivo, "touchmove", [{ clientX: endX, clientY: endY }], t0 + duracion / 2);
    disparar(objetivo, "touchend", [], t0 + duracion, [{ clientX: endX, clientY: endY }]);
}

function renderHoja(
    { side = "bottom", onOpenChange = vi.fn() }: { side?: "bottom" | "right"; onOpenChange?: (open: boolean) => void } = {},
) {
    render(
        <Sheet open onOpenChange={onOpenChange}>
            <SheetContent side={side}>
                <SheetTitle>Hoja de prueba</SheetTitle>
                <input aria-label="Campo de prueba" />
                <textarea aria-label="Area de prueba" />
                <select aria-label="Selector de prueba">
                    <option>Uno</option>
                </select>
                <div aria-label="Texto editable" contentEditable="true" suppressContentEditableWarning>
                    Editable
                </div>
                <div data-testid="lista-desplazable" style={{ overflowY: "auto", height: 80 }}>
                    <p>Elemento de la lista</p>
                </div>
                <p>Contenido de la hoja</p>
            </SheetContent>
        </Sheet>,
    );
    return { onOpenChange, dialog: screen.getByRole("dialog") };
}

describe("SheetContent deslizable (#532)", () => {
    afterEach(() => {
        vi.useRealTimers();
    });

    // Issue #532: un arrastre hacia abajo de 120 px lento cierra la hoja.
    it("deslizar 120 px hacia abajo de forma lenta llama a onOpenChange(false)", () => {
        const { onOpenChange, dialog } = renderHoja();

        gesto(dialog, { endY: 420, duracion: 500 });

        expect(onOpenChange).toHaveBeenCalledWith(false);
    });

    // Issue #532: el umbral de cierre es de 100 px; 99 px lentos no cierran.
    it("99 px hacia abajo de forma lenta no cierra la hoja", () => {
        const { onOpenChange, dialog } = renderHoja();

        gesto(dialog, { endY: 399, duracion: 500 });

        expect(onOpenChange).not.toHaveBeenCalled();
        expect(dialog.style.transform).toBe("");
    });

    // Issue #532: exactamente 100 px lentos ya cierran (>= 100).
    it("100 px hacia abajo de forma lenta cierra la hoja", () => {
        const { onOpenChange, dialog } = renderHoja();

        gesto(dialog, { endY: 400, duracion: 500 });

        expect(onOpenChange).toHaveBeenCalledWith(false);
    });

    // Issue #532: durante el arrastre el transform en linea sigue al dedo.
    it("durante el arrastre fija style.transform a translateY(<dy>px)", () => {
        const { dialog } = renderHoja();

        disparar(dialog, "touchstart", [{ clientX: 100, clientY: 300 }], 1000);
        disparar(dialog, "touchmove", [{ clientX: 100, clientY: 360 }], 1100);

        expect(dialog.style.transform).toBe("translateY(60px)");
    });

    // Issue #532: un gesto corto (30 px) y lento (>= 300 ms) no cierra y el transform vuelve a vacio.
    it("un gesto de 30 px lento no cierra y el transform vuelve a vacio", () => {
        const { onOpenChange, dialog } = renderHoja();

        disparar(dialog, "touchstart", [{ clientX: 100, clientY: 300 }], 1000);
        disparar(dialog, "touchmove", [{ clientX: 100, clientY: 330 }], 1150);
        expect(dialog.style.transform).toBe("translateY(30px)");
        disparar(dialog, "touchend", [], 1300, [{ clientX: 100, clientY: 330 }]);

        expect(onOpenChange).not.toHaveBeenCalled();
        expect(dialog.style.transform).toBe("");
    });

    // Issue #532: rapido = al menos 0.5 px/ms y 40 px; 60 px en 100 ms (0.6 px/ms) cierra.
    it("un gesto rapido de 60 px (0.6 px/ms) cierra la hoja", () => {
        const { onOpenChange, dialog } = renderHoja();

        gesto(dialog, { endY: 360, duracion: 100 });

        expect(onOpenChange).toHaveBeenCalledWith(false);
    });

    // Issue #532: por debajo de 40 px no cuenta como gesto rapido aunque la velocidad sea alta.
    it("un gesto de 39 px muy rapido (0.78 px/ms) no cierra la hoja", () => {
        const { onOpenChange, dialog } = renderHoja();

        gesto(dialog, { endY: 339, duracion: 50 });

        expect(onOpenChange).not.toHaveBeenCalled();
        expect(dialog.style.transform).toBe("");
    });

    // Issue #532: por debajo de 0.5 px/ms no cuenta como gesto rapido aunque supere 40 px.
    it("un gesto de 50 px a 0.33 px/ms no cierra la hoja", () => {
        const { onOpenChange, dialog } = renderHoja();

        gesto(dialog, { endY: 350, duracion: 150 });

        expect(onOpenChange).not.toHaveBeenCalled();
        expect(dialog.style.transform).toBe("");
    });

    // Issue #532: si el contenido ya esta desplazado (scrollTop > 0) el gesto no arrastra.
    it("no arrastra ni cierra si el contenedor tiene scrollTop mayor que 0 al empezar", () => {
        const { onOpenChange, dialog } = renderHoja();
        Object.defineProperty(dialog, "scrollTop", { value: 40, configurable: true });

        gesto(dialog, { endY: 420, duracion: 500 });

        expect(onOpenChange).not.toHaveBeenCalled();
        expect(dialog.style.transform).toBe("");
    });

    // Issue #532: un ancestro con scroll entre el objetivo y la hoja tambien bloquea el gesto.
    it("no arrastra ni cierra si un ancestro con scroll entre el objetivo y la hoja tiene scrollTop mayor que 0", () => {
        const { onOpenChange, dialog } = renderHoja();
        const lista = screen.getByTestId("lista-desplazable");
        Object.defineProperty(lista, "scrollTop", { value: 25, configurable: true });

        gesto(lista.querySelector("p") as Element, { endY: 420, duracion: 500 });

        expect(onOpenChange).not.toHaveBeenCalled();
        expect(dialog.style.transform).toBe("");
    });

    // Issue #532: un gesto hacia arriba no arrastra ni cierra.
    it("un gesto hacia arriba no arrastra ni cierra la hoja", () => {
        const { onOpenChange, dialog } = renderHoja();

        disparar(dialog, "touchstart", [{ clientX: 100, clientY: 300 }], 1000);
        disparar(dialog, "touchmove", [{ clientX: 100, clientY: 220 }], 1100);

        expect(dialog.style.transform).toBe("");
        disparar(dialog, "touchend", [], 1500, [{ clientX: 100, clientY: 220 }]);
        expect(onOpenChange).not.toHaveBeenCalled();
    });

    // Issue #532: un gesto mas horizontal que vertical no arrastra ni cierra.
    it("un gesto mas horizontal que vertical no arrastra ni cierra la hoja", () => {
        const { onOpenChange, dialog } = renderHoja();

        gesto(dialog, { endX: 180, endY: 360, duracion: 500 });

        expect(onOpenChange).not.toHaveBeenCalled();
        expect(dialog.style.transform).toBe("");
    });

    // Issue #532: con dos dedos (pellizco o zoom) el gesto no arrastra ni cierra.
    it("con mas de un dedo no arrastra ni cierra la hoja", () => {
        const { onOpenChange, dialog } = renderHoja();

        disparar(dialog, "touchstart", [{ clientX: 100, clientY: 300 }, { clientX: 200, clientY: 300 }], 1000);
        disparar(dialog, "touchmove", [{ clientX: 100, clientY: 420 }, { clientX: 200, clientY: 420 }], 1250);
        disparar(dialog, "touchend", [], 1500, [{ clientX: 100, clientY: 420 }]);

        expect(onOpenChange).not.toHaveBeenCalled();
        expect(dialog.style.transform).toBe("");
    });

    // Issue #532: el toque que empieza en un campo de texto no arrastra la hoja.
    it.each([
        ["input", "Campo de prueba"],
        ["textarea", "Area de prueba"],
        ["select", "Selector de prueba"],
        ["contenteditable", "Texto editable"],
    ])("un toque que empieza en %s no arrastra ni cierra la hoja", (_tipo, etiqueta) => {
        const { onOpenChange, dialog } = renderHoja();

        gesto(screen.getByLabelText(etiqueta), { endY: 420, duracion: 500 });

        expect(onOpenChange).not.toHaveBeenCalled();
        expect(dialog.style.transform).toBe("");
    });

    // Issue #532: side="right" no tiene gesto de cierre.
    it('con side="right" no hay gesto: no arrastra ni cierra', () => {
        const { onOpenChange, dialog } = renderHoja({ side: "right" });

        gesto(dialog, { endY: 420, duracion: 500 });

        expect(onOpenChange).not.toHaveBeenCalled();
        expect(dialog.style.transform).toBe("");
    });

    // Issue #532: el tirador decorativo solo existe en la hoja inferior y se oculta a lectores de pantalla.
    it('en side="bottom" hay un tirador decorativo con aria-hidden', () => {
        renderHoja({ side: "bottom" });

        const tirador = screen.getByTestId("sheet-handle");
        expect(tirador).toHaveAttribute("aria-hidden", "true");
    });

    // Issue #532: en side="right" no se pinta el tirador.
    it('en side="right" no hay tirador decorativo', () => {
        renderHoja({ side: "right" });

        expect(screen.queryByTestId("sheet-handle")).not.toBeInTheDocument();
    });

    // Issue #532: si el padre rechaza el cierre, a los 400 ms el transform se limpia.
    it("si el padre rechaza el cierre el transform se limpia a los 400 ms", () => {
        vi.useFakeTimers();
        const onOpenChange = vi.fn();
        const { dialog } = renderHoja({ onOpenChange });

        gesto(dialog, { endY: 420, duracion: 500 });
        expect(onOpenChange).toHaveBeenCalledWith(false);

        act(() => {
            vi.advanceTimersByTime(399);
        });
        expect(dialog.style.transform).not.toBe("");

        act(() => {
            vi.advanceTimersByTime(1);
        });
        expect(dialog.style.transform).toBe("");
    });
});
