"use client";

import { useNovedades } from "@/context/NovedadesContext";
import { APP_VERSION } from "@/lib/config";
import { cn } from "@/lib/utils";

/**
 * Muestra la version desplegada de la aplicacion. Sin version fijada en el build
 * se muestra "dev" sin prefijo. Al pulsarla se abren las novedades (#537) del
 * NovedadesProvider compartido (#614), que no monta un dialogo propio.
 */
export function AppVersion({ className }: { className?: string }) {
    const { abrirNovedades } = useNovedades();
    const etiqueta = APP_VERSION === "dev" ? APP_VERSION : `v${APP_VERSION}`;

    return (
        <button
            type="button"
            data-testid="app-version"
            aria-label={`Ver novedades, versión ${etiqueta}`}
            onClick={abrirNovedades}
            className={cn(
                "-my-2 inline-flex min-h-11 items-center px-3 text-xs text-muted-foreground hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                className,
            )}
        >
            {etiqueta}
        </button>
    );
}
