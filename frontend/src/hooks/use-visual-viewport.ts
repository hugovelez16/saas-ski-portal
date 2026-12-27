"use client";

import { useEffect, useState } from "react";

/** Diferencia minima entre innerHeight y la altura visual para considerar el teclado abierto. */
export const KEYBOARD_THRESHOLD_PX = 120;

export interface VisualViewportState {
    /** Altura del viewport visual en px; null hasta que el cliente la conoce. */
    height: number | null;
    /** Desplazamiento superior del viewport visual en px; 0 con el teclado cerrado (#649). */
    offsetTop: number;
    /** true cuando el teclado virtual parece estar abierto. */
    keyboardOpen: boolean;
}

const INITIAL_STATE: VisualViewportState = {
    height: null,
    offsetTop: 0,
    keyboardOpen: false,
};

function getViewportWidth(vv: VisualViewport): number {
    return typeof vv.width === "number" && vv.width > 0 ? vv.width : window.innerWidth;
}

/**
 * Sigue window.visualViewport (teclado virtual en movil). Sin visualViewport
 * devuelve los valores iniciales y no suscribe nada.
 */
export function useVisualViewport(): VisualViewportState {
    const [state, setState] = useState<VisualViewportState>(INITIAL_STATE);

    useEffect(() => {
        const vv = window.visualViewport;
        if (!vv) return;

        let baselineHeight = Math.max(window.innerHeight, vv.height);
        let lastWidth = getViewportWidth(vv);
        let published: VisualViewportState | null = null;

        const update = () => {
            const currentWidth = getViewportWidth(vv);
            const currentMax = Math.max(window.innerHeight, vv.height);

            if (currentWidth !== lastWidth) {
                lastWidth = currentWidth;
                baselineHeight = currentMax;
            } else if (currentMax > baselineHeight) {
                baselineHeight = currentMax;
            }

            const nextHeight = vv.height;
            const nextKeyboardOpen = baselineHeight - nextHeight > KEYBOARD_THRESHOLD_PX;
            // Issue #649: sin teclado no se publica offsetTop, para que el scroll/rebote no re-renderice.
            const nextOffsetTop = nextKeyboardOpen ? vv.offsetTop : 0;

            // Issue #649: sin cambios no se llama a setState, para evitar renders extra.
            if (
                published !== null &&
                published.height === nextHeight &&
                published.offsetTop === nextOffsetTop &&
                published.keyboardOpen === nextKeyboardOpen
            ) {
                return;
            }
            published = { height: nextHeight, offsetTop: nextOffsetTop, keyboardOpen: nextKeyboardOpen };
            setState(published);
        };

        update();
        vv.addEventListener("resize", update);
        vv.addEventListener("scroll", update);
        window.addEventListener("resize", update);
        return () => {
            vv.removeEventListener("resize", update);
            vv.removeEventListener("scroll", update);
            window.removeEventListener("resize", update);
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
