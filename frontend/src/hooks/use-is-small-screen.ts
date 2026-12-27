"use client";

import { useSyncExternalStore } from "react";

const SMALL_SCREEN_QUERY = "(max-width: 639px)";

function subscribe(onChange: () => void): () => void {
    if (typeof window.matchMedia !== "function") return () => {};
    const media = window.matchMedia(SMALL_SCREEN_QUERY);
    media.addEventListener?.("change", onChange);
    return () => media.removeEventListener?.("change", onChange);
}

function getSnapshot(): boolean {
    return typeof window.matchMedia === "function" && Boolean(window.matchMedia(SMALL_SCREEN_QUERY)?.matches);
}

/** Pantalla por debajo del breakpoint `sm` de Tailwind (#644). */
export function useIsSmallScreen(): boolean {
    return useSyncExternalStore(subscribe, getSnapshot, () => false);
}
