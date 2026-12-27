"use client";

import { useEffect, useRef } from "react";
import { isEditableField } from "@/hooks/use-visual-viewport";

const CLOSE_DISTANCE_PX = 100;
const FLICK_DISTANCE_PX = 40;
const FLICK_VELOCITY_PX_MS = 0.5;
const RESET_DELAY_MS = 400;

interface Gesture {
    x: number;
    y: number;
    time: number;
    dragging: boolean;
    transition: string;
}

// El gesto no empieza en campos editables ni con contenido ya desplazado.
function canStartGesture(target: EventTarget | null, node: HTMLElement): boolean {
    if (!(target instanceof Element)) return false;
    if (isEditableField(target) || target.closest('[contenteditable]:not([contenteditable="false"])')) {
        return false;
    }
    for (let element: Element | null = target; element; element = element.parentElement) {
        if (element.scrollTop > 0) return false;
        if (element === node) break;
    }
    return true;
}

/** Cierra una hoja inferior al deslizarla hacia abajo (#532). */
export function useSwipeToClose(
    node: HTMLElement | null,
    enabled: boolean,
    onClose: () => void,
    canClose?: () => boolean,
): void {
    const onCloseRef = useRef(onClose);
    const canCloseRef = useRef(canClose);

    useEffect(() => {
        onCloseRef.current = onClose;
        canCloseRef.current = canClose;
    }, [onClose, canClose]);

    useEffect(() => {
        if (!node || !enabled) return;

        let gesture: Gesture | null = null;
        let timer: ReturnType<typeof setTimeout> | undefined;

        const cancel = () => {
            if (gesture?.dragging) {
                node.style.transition = gesture.transition;
                node.style.transform = "";
            }
            gesture = null;
        };

        const handleStart = (event: TouchEvent) => {
            cancel();
            if (event.touches.length !== 1 || !canStartGesture(event.target, node)) return;
            const { clientX, clientY } = event.touches[0];
            gesture = { x: clientX, y: clientY, time: event.timeStamp, dragging: false, transition: "" };
        };

        const handleMove = (event: TouchEvent) => {
            if (!gesture) return;
            if (event.touches.length !== 1) {
                cancel();
                return;
            }
            const dx = event.touches[0].clientX - gesture.x;
            const dy = event.touches[0].clientY - gesture.y;
            // El primer movimiento decide entre arrastrar o dejar el scroll nativo.
            if (!gesture.dragging) {
                if (dy <= 0 || Math.abs(dx) > dy) {
                    gesture = null;
                    return;
                }
                gesture.dragging = true;
                gesture.transition = node.style.transition;
            }
            if (event.cancelable) event.preventDefault();
            node.style.transition = "none";
            node.style.transform = `translateY(${Math.max(0, dy)}px)`;
        };

        const handleEnd = (event: TouchEvent) => {
            const current = gesture;
            gesture = null;
            if (!current?.dragging) return;

            node.style.transition = current.transition;
            const dy = event.changedTouches[0].clientY - current.y;
            const velocity = dy / (event.timeStamp - current.time);
            const shouldClose =
                dy >= CLOSE_DISTANCE_PX || (dy >= FLICK_DISTANCE_PX && velocity >= FLICK_VELOCITY_PX_MS);
            if (!shouldClose || canCloseRef.current?.() === false) {
                node.style.transform = "";
                return;
            }

            // El transform se mantiene para que la animacion de salida parta de ahi.
            onCloseRef.current();
            clearTimeout(timer);
            timer = setTimeout(() => {
                if (node.isConnected) node.style.transform = "";
            }, RESET_DELAY_MS);
        };

        node.addEventListener("touchstart", handleStart);
        node.addEventListener("touchmove", handleMove, { passive: false });
        node.addEventListener("touchend", handleEnd);
        node.addEventListener("touchcancel", cancel);
        return () => {
            node.removeEventListener("touchstart", handleStart);
            node.removeEventListener("touchmove", handleMove);
            node.removeEventListener("touchend", handleEnd);
            node.removeEventListener("touchcancel", cancel);
            clearTimeout(timer);
        };
    }, [node, enabled]);
}
