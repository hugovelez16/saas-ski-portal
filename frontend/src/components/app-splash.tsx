import { Loader2 } from "lucide-react";

/**
 * Pantalla de carga unica de la app. Usa el mismo fondo que la aplicacion para no parpadear.
 */
export function AppSplash() {
    return (
        <div className="flex h-dvh items-center justify-center bg-slate-50">
            <div role="status">
                <Loader2 className="h-6 w-6 animate-spin text-slate-400" aria-hidden="true" />
                <span className="sr-only">Cargando</span>
            </div>
        </div>
    );
}
