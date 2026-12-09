"use client";

import { useEffect, useState } from "react";

/** Diferencia minima entre innerHeight y la altura visual para considerar el teclado abierto. */
export const KEYBOARD_THRESHOLD_PX = 120;

export interface VisualViewportState {
    /** Altura del viewport visual en px; null hasta que el cliente la conoce. */
    height: number | null;
    /** Desplazamiento superior del viewport visual en px. */
    offsetTop: number;
    /** true cuando el teclado virtual parece estar abierto. */
    keyboardOpen: boolean;
}

const INITIAL_STATE: VisualViewportState = {
    height: null,
    offsetTop: 0,
    keyboardOpen: false,
};

/**
 * Sigue window.visualViewport (teclado virtual en movil). Sin visualViewport
 * devuelve los valores iniciales y no suscribe nada.
 */
export function useVisualViewport(): VisualViewportState {
    const [state, setState] = useState<VisualViewportState>(INITIAL_STATE);

    useEffect(() => {
        const vv = window.visualViewport;
        if (!vv) return;

        const update = () => {
            setState({
                height: vv.height,
                offsetTop: vv.offsetTop,
                keyboardOpen: window.innerHeight - vv.height > KEYBOARD_THRESHOLD_PX,
            });
        };

        update();
        vv.addEventListener("resize", update);
        vv.addEventListener("scroll", update);
        return () => {
            vv.removeEventListener("resize", update);
            vv.removeEventListener("scroll", update);
        };
    }, []);

    return state;
}

const EDITABLE_TAGS = new Set(["INPUT", "TEXTAREA", "SELECT"]);

/** Indica si el nodo es un campo de formulario editable. */
export function isEditableField(element: EventTarget | null): element is HTMLElement {
    if (!(element instanceof HTMLElement)) return false;
    return EDITABLE_TAGS.has(element.tagName) || Boolean(element.isContentEditable);
}

/**
 * Mantiene visible dentro de su contenedor con scroll el campo enfocado
 * cuando se abre el teclado virtual o cambia el foco.
 */
export function scrollFocusedFieldIntoView(
    container: HTMLElement | null,
    target?: EventTarget | null,
): void {
    if (!container || typeof document === "undefined") return;
    const candidate = target ?? document.activeElement;
    if (!isEditableField(candidate) || !container.contains(candidate)) return;
    if (typeof candidate.scrollIntoView === "function") {
        candidate.scrollIntoView({ block: "nearest" });
    }
}
