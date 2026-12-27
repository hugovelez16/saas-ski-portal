"use client";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export const GROSS_RATE_MODE_LABEL = "Tarifa bruta (se descuentan los impuestos)";
export const NET_RATE_MODE_LABEL = "Tarifa neta (sin deducción)";
export const SWITCH_TO_GROSS_LABEL = "Cambiar a tarifa bruta";
export const SWITCH_TO_NET_LABEL = "Cambiar a tarifa neta";

export interface RateModeFieldProps {
    isGross: boolean;
    onChange: (isGross: boolean) => void;
    disabled?: boolean;
    className?: string;
}

/**
 * Muestra el estado actual (tarifa neta o bruta) como texto fijo y debajo un boton
 * con la acción de cambio, evitando la ambigüedad de un interruptor.
 */
export function RateModeField({
    isGross,
    onChange,
    disabled = false,
    className,
}: RateModeFieldProps) {
    const stateLabel = isGross ? GROSS_RATE_MODE_LABEL : NET_RATE_MODE_LABEL;
    const actionLabel = isGross ? SWITCH_TO_NET_LABEL : SWITCH_TO_GROSS_LABEL;

    return (
        <div
            className={cn(
                "flex min-w-0 flex-col items-start gap-2 rounded-md border border-slate-200 bg-white px-3 py-2.5",
                className
            )}
        >
            <p
                aria-live="polite"
                className="min-w-0 break-words text-sm font-medium text-slate-900"
            >
                {stateLabel}
            </p>
            <Button
                type="button"
                data-dirty-control
                variant="outline"
                size="sm"
                disabled={disabled}
                onClick={() => onChange(!isGross)}
                className="min-h-11 sm:min-h-9"
            >
                {actionLabel}
            </Button>
        </div>
    );
}
