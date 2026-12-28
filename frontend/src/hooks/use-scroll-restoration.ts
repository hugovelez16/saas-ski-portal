// Issue #645: restaura la posicion de scroll del contenedor movil (<main>) al volver atras.
// Next no restaura el scroll porque el documento no es el contenedor que hace scroll.
import { useEffect, useRef, type RefObject } from "react"

// Tiempo maximo para reintentar la restauracion mientras el contenido termina de cargar.
const RESTORE_TIMEOUT_MS = 1000

// Posiciones por clave (ruta). Vive a nivel de modulo: sobrevive a los cambios de pagina dentro de la sesion.
const scrollPositions = new Map<string, number>()

export function saveScrollPosition(key: string, top: number): void {
    scrollPositions.set(key, top)
}

export function getScrollPosition(key: string): number | undefined {
    return scrollPositions.get(key)
}

export function clearScrollPositions(): void {
    scrollPositions.clear()
}

// Indica que la proxima navegacion es hacia atras (boton Volver o popstate del navegador).
// Se consume en el siguiente cambio de clave: el resto de navegaciones empiezan arriba.
let backNavigationPending = false

export function markBackNavigation(): void {
    backNavigationPending = true
}

export function clearBackNavigation(): void {
    backNavigationPending = false
}

// requestAnimationFrame con respaldo en setTimeout para entornos sin rAF (jsdom antiguo, SSR).
function scheduleFrame(callback: () => void): number {
    return typeof requestAnimationFrame === "function"
        ? requestAnimationFrame(callback)
        : window.setTimeout(callback, 16)
}

function cancelFrame(id: number): void {
    if (typeof cancelAnimationFrame === "function") {
        cancelAnimationFrame(id)
    } else {
        window.clearTimeout(id)
    }
}

/**
 * Fija scrollTop a `target` reintentando cada frame hasta alcanzarlo o agotar RESTORE_TIMEOUT_MS,
 * porque el contenido puede tardar en renderizarse. Devuelve la funcion de cancelacion.
 */
function restoreScroll(el: HTMLElement, target: number): () => void {
    const deadline = Date.now() + RESTORE_TIMEOUT_MS
    let frame: number | undefined

    const attempt = () => {
        el.scrollTop = target
        if (Math.abs(el.scrollTop - target) < 1 || Date.now() >= deadline) {
            frame = undefined
            return
        }
        frame = scheduleFrame(attempt)
    }

    attempt()

    return () => {
        if (frame !== undefined) cancelFrame(frame)
        frame = undefined
    }
}

export function useScrollRestoration(ref: RefObject<HTMLElement | null>, key: string): void {
    const keyRef = useRef(key)
    const prevKeyRef = useRef(key)
    const cancelRestoreRef = useRef<(() => void) | undefined>(undefined)

    // Guarda la posicion de scroll bajo la clave actual mientras el usuario se desplaza.
    useEffect(() => {
        const el = ref.current
        if (!el) return

        let frame: number | undefined
        const onScroll = () => {
            if (frame !== undefined) return
            frame = scheduleFrame(() => {
                frame = undefined
                saveScrollPosition(keyRef.current, el.scrollTop)
            })
        }

        el.addEventListener("scroll", onScroll, { passive: true })
        return () => {
            el.removeEventListener("scroll", onScroll)
            if (frame !== undefined) cancelFrame(frame)
        }
    }, [ref])

    // Al cambiar de clave: guarda la posicion anterior y restaura (back) o vuelve arriba (resto de navegaciones).
    useEffect(() => {
        const prevKey = prevKeyRef.current
        keyRef.current = key
        if (prevKey === key) return
        prevKeyRef.current = key

        cancelRestoreRef.current?.()
        cancelRestoreRef.current = undefined

        const el = ref.current
        if (!el) return

        saveScrollPosition(prevKey, el.scrollTop)

        const isBack = backNavigationPending
        backNavigationPending = false
        const saved = isBack ? getScrollPosition(key) : undefined
        if (saved !== undefined) {
            cancelRestoreRef.current = restoreScroll(el, saved)
        } else {
            el.scrollTop = 0
        }
    }, [key, ref])

    // El boton atras del navegador o del sistema dispara popstate: la siguiente navegacion es "back".
    useEffect(() => {
        window.addEventListener("popstate", markBackNavigation)
        return () => window.removeEventListener("popstate", markBackNavigation)
    }, [])

    // Cancela cualquier reintento pendiente al desmontar.
    useEffect(() => {
        return () => {
            cancelRestoreRef.current?.()
        }
    }, [])
}
