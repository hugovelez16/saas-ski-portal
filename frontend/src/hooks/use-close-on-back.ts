"use client";

import { useEffect, useRef } from "react";

import { hasUnsavedChanges } from "@/hooks/use-unsaved-changes";

// Issue #743: el atras del sistema cierra la hoja o el dialogo abierto antes de cambiar de pantalla.
// Cada overlay abierto tiene una entrada en el historial, con la misma URL y marcada con su nivel (1..n).
// Las entradas son intercambiables: solo importa que haya tantas como overlays, asi que cerrar uno y
// abrir otro a la vez no toca el historial. Los popstate propios se consumen en captura para que ni
// Next, ni la restauracion de scroll, ni el guard de cambios sin guardar los vean.

interface Overlay {
    close: () => void;
    isStillOpen: () => boolean;
    active: boolean;
}

let stack: Overlay[] = [];
// Hay un history.go() propio en vuelo.
let traversing = false;
let scheduled: number | undefined;
// URL en la que se aplicaron las entradas por ultima vez.
let overlayHref = "";
let listening = false;
// URL desde la que se ha pulsado un enlace de un overlay y cuya navegacion puede seguir en vuelo.
let leavingHref: string | null = null;
// El guard de cambios sin guardar ha pedido retirar su centinela junto con las entradas de overlay.
let dropSentinel = false;

/** Avisa de que un overlay que se cierra va a navegar sin pasar por un enlace. */
export function markOverlayNavigation(): void {
    leavingHref = window.location.href;
}

/**
 * Retira la centinela del guard. Con overlays de por medio lo hace este modulo, en un solo recorrido:
 * dos recorridos cruzados dejan entradas huerfanas. Devuelve false si no hay overlays.
 */
export function removeSentinelEntry(): boolean {
    if (stack.length === 0 && overlayHistoryLevel() === 0) return false;
    dropSentinel = true;
    schedule();
    return true;
}

// Recorrer el historial con una navegacion en vuelo la cancela: la entrada se deja y se salta al volver.
function handleLinkClick(event: MouseEvent): void {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    // Con cambios sin guardar el guard retiene la navegacion.
    if (hasUnsavedChanges() || !(event.target instanceof Element)) return;
    const anchor = event.target.closest<HTMLAnchorElement>('[role="dialog"] a[href]');
    if (!anchor || anchor.hasAttribute("download") || (anchor.target && anchor.target !== "_self")) return;
    const url = new URL(anchor.href, window.location.href);
    if (url.origin !== window.location.origin) return;
    if (url.pathname + url.search === window.location.pathname + window.location.search) return;
    leavingHref = window.location.href;
}

/** Numero de entradas de overlay por debajo de la entrada actual, ella incluida. */
export function overlayHistoryLevel(): number {
    return (window.history.state as { __overlay?: number } | null)?.__overlay ?? 0;
}

function withLevel(level: number): Record<string, unknown> {
    // Se conserva el estado previo: sin las claves de Next, su popstate recargaria la pagina.
    return { ...(window.history.state as Record<string, unknown> | null), __overlay: level };
}

// Iguala las entradas del historial con los overlays abiertos.
function reconcile(): void {
    // El diferido puede ejecutarse con el entorno ya desmontado (tests).
    if (traversing || typeof window === "undefined") return;
    const level = overlayHistoryLevel();
    if (stack.length > 0) overlayHref = window.location.href;
    if (dropSentinel) {
        // Centinela y overlays suman level + 1 entradas: se baja a la pagina y despues se reponen.
        dropSentinel = false;
        traversing = true;
        window.history.go(-(level + 1));
    } else if (stack.length > level) {
        for (let next = level + 1; next <= stack.length; next++) {
            window.history.pushState(withLevel(next), "");
        }
    } else if (stack.length < level && leavingHref !== window.location.href) {
        traversing = true;
        window.history.go(stack.length - level);
    }
}

// En diferido: un cierre y una apertura en el mismo ciclo se compensan.
function schedule(): void {
    if (scheduled !== undefined) return;
    scheduled = window.setTimeout(() => {
        scheduled = undefined;
        reconcile();
    }, 0);
}

function handlePopState(event: PopStateEvent): void {
    const level = overlayHistoryLevel();
    leavingHref = null;

    if (traversing) {
        traversing = false;
        event.stopImmediatePropagation();
        // Una entrada copiada por otro (centinela del guard) puede dejar una marca sobrante.
        if (level > stack.length) window.history.replaceState(withLevel(stack.length), "");
        schedule();
        return;
    }

    if (level < stack.length) {
        const closing = stack.splice(level);
        // Con otra URL se ha saltado a otra pantalla: el evento sigue su curso.
        if (window.location.href === overlayHref) event.stopImmediatePropagation();
        for (let i = closing.length - 1; i >= 0; i--) closing[i].close();
        window.setTimeout(() => {
            // Un cierre rechazado (envio en curso) recupera su entrada.
            const refused = closing.filter((overlay) => overlay.active && overlay.isStillOpen());
            if (refused.length === 0) return;
            stack.push(...refused);
            reconcile();
        }, 0);
        return;
    }

    // Entrada huerfana (se navego desde dentro de un overlay): la pantalla se pinta y se salta el duplicado.
    if (level > stack.length && !hasUnsavedChanges()) {
        traversing = true;
        window.history.go(stack.length - level);
    }
}

function register(overlay: Overlay): () => void {
    if (!listening) {
        window.addEventListener("popstate", handlePopState, true);
        window.addEventListener("click", handleLinkClick, true);
        listening = true;
    }
    stack.push(overlay);
    leavingHref = null;
    schedule();
    return () => {
        overlay.active = false;
        stack = stack.filter((other) => other !== overlay);
        schedule();
    };
}

/** Solo para tests. */
export function resetCloseOnBackState(): void {
    stack = [];
    traversing = false;
    overlayHref = "";
    leavingHref = null;
    dropSentinel = false;
    if (scheduled !== undefined) window.clearTimeout(scheduled);
    scheduled = undefined;
}

export function useCloseOnBack(
    open: boolean,
    onOpenChange: (open: boolean) => void,
    isStillOpen: () => boolean = () => true,
): void {
    const latest = useRef({ onOpenChange, isStillOpen });
    useEffect(() => {
        latest.current = { onOpenChange, isStillOpen };
    });

    useEffect(() => {
        if (!open) return;
        return register({
            close: () => latest.current.onOpenChange(false),
            isStillOpen: () => latest.current.isStillOpen(),
            active: true,
        });
    }, [open]);
}
