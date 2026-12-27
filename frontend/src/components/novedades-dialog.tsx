"use client";

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { useMobileLayout } from "@/hooks/use-mobile-layout";
import { NOVEDADES, ordenarNovedades, type Novedad } from "@/content/novedades";

/** Cuantas versiones se muestran como maximo. */
const MAX_VERSIONES = 5;

type NovedadesDialogProps = {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    /** Version desplegada, sin prefijo "v". Se resalta su entrada si existe. */
    versionActual?: string;
    /** Contenido a mostrar. Por defecto, el fichero versionado de novedades. */
    novedades?: readonly Novedad[];
};

function formatearFecha(fecha: string): string {
    const [anio, mes, dia] = fecha.split("-").map(Number);
    if (!anio || !mes || !dia) return fecha;
    return new Date(anio, mes - 1, dia).toLocaleDateString("es-ES", {
        day: "numeric",
        month: "long",
        year: "numeric",
    });
}

function ListaNovedades({ novedades, versionActual }: { novedades: Novedad[]; versionActual?: string }) {
    if (novedades.length === 0) {
        return <p className="text-sm text-muted-foreground">Todavía no hay novedades que mostrar.</p>;
    }

    return (
        <ul data-testid="novedades-lista" className="space-y-5">
            {novedades.map((novedad) => (
                <li key={novedad.version} data-testid="novedad-version">
                    <h3 className="text-sm font-semibold">
                        v{novedad.version}
                        {novedad.version === versionActual && (
                            <span className="ml-2 rounded-full bg-secondary px-2 py-0.5 text-xs font-normal text-muted-foreground">
                                Tu versión
                            </span>
                        )}
                    </h3>
                    <p className="text-xs text-muted-foreground">{formatearFecha(novedad.fecha)}</p>
                    <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
                        {novedad.puntos.map((punto) => (
                            <li key={punto}>{punto}</li>
                        ))}
                    </ul>
                </li>
            ))}
        </ul>
    );
}

/**
 * Novedades de las ultimas versiones: hoja inferior en movil y dialogo en escritorio.
 * Si la version actual no tiene entrada, muestra igualmente las ultimas publicadas.
 */
export function NovedadesDialog({
    open,
    onOpenChange,
    versionActual,
    novedades = NOVEDADES,
}: NovedadesDialogProps) {
    const esMovil = useMobileLayout();
    const recientes = ordenarNovedades(novedades).slice(0, MAX_VERSIONES);
    const descripcion = "Lo nuevo de cada versión de la aplicación.";

    if (esMovil) {
        return (
            <Sheet open={open} onOpenChange={onOpenChange}>
                <SheetContent side="bottom" className="max-h-[85dvh] overflow-y-auto">
                    <SheetHeader>
                        <SheetTitle>Novedades</SheetTitle>
                        <SheetDescription>{descripcion}</SheetDescription>
                    </SheetHeader>
                    <div className="mt-4">
                        <ListaNovedades novedades={recientes} versionActual={versionActual} />
                    </div>
                </SheetContent>
            </Sheet>
        );
    }

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-md">
                <DialogHeader>
                    <DialogTitle>Novedades</DialogTitle>
                    <DialogDescription>{descripcion}</DialogDescription>
                </DialogHeader>
                <ListaNovedades novedades={recientes} versionActual={versionActual} />
            </DialogContent>
        </Dialog>
    );
}
