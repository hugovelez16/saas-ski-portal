"use client"

import type { ReactNode } from "react"
import { ArrowLeft } from "lucide-react"
import { useNavRouter } from "@/hooks/use-nav-router"
import { cn } from "@/lib/utils"
import { setNavDirection } from "@/lib/nav-direction"

interface BackButtonProps {
    /** Ruta de reserva cuando no hay historial propio. */
    fallbackHref: string
    className?: string
    children?: ReactNode
}

// canGoBack solo cuenta entradas del mismo origen; sin Navigation API se usa history.length.
function hasOwnHistory(): boolean {
    const { navigation } = window as unknown as { navigation?: { canGoBack?: boolean } }
    return navigation ? Boolean(navigation.canGoBack) : window.history.length > 1
}

// Issue #532: boton "Volver" del shell movil y de las paginas legales.
export function BackButton({ fallbackHref, className, children }: BackButtonProps) {
    const router = useNavRouter()

    return (
        <button
            type="button"
            aria-label="Volver"
            className={cn(
                "flex min-h-11 min-w-11 items-center justify-center rounded-md focus:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                className,
            )}
            onClick={() => {
                // Issue #645: el boton siempre retrocede; la direccion "back" se fija antes de navegar.
                setNavDirection("back")
                if (hasOwnHistory()) {
                    router.back()
                } else {
                    // replace recalcula la direccion frente a la ruta actual; el fallback suele ser un nivel superior.
                    router.replace(fallbackHref)
                }
            }}
        >
            <ArrowLeft className="h-5 w-5" aria-hidden="true" />
            {children}
        </button>
    )
}
