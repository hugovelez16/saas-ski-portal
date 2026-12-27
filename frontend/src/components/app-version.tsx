import { APP_VERSION } from "@/lib/config";
import { cn } from "@/lib/utils";

/**
 * Etiqueta de la version desplegada. Sin version fijada en el build se usa "dev"
 * sin prefijo. Es solo texto (#643): no abre nada; las novedades se abren desde
 * la entrada "Novedades" que la muestra junto a su nombre.
 */
export const VERSION_LABEL = APP_VERSION === "dev" ? APP_VERSION : `v${APP_VERSION}`;

export function AppVersion({ className }: { className?: string }) {
    return (
        <span data-testid="app-version" className={cn("text-xs text-muted-foreground", className)}>
            {VERSION_LABEL}
        </span>
    );
}
