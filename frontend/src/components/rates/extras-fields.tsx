"use client";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { parseRateInputValue, type ExtraFormEntry } from "@/lib/utils/rate-form";
import { normalizeWorklogOptions, perUnitLabel } from "@/lib/worklog-definitions";

interface ExtrasFieldsProps {
    /** Opciones (pluses) del tipo de turno: cadenas u objetos `{ name, per_unit }`. Sin opciones no se muestra nada. */
    options: unknown;
    /** Unidad del tipo de turno (`hours`, `days`, `fixed`). Solo afecta al texto del modo por unidad. */
    unit?: string;
    value: Record<string, ExtraFormEntry> | undefined;
    onChange: (next: Record<string, ExtraFormEntry>) => void;
    disabled?: boolean;
    /** Prefijo para ids y data-testid (normalmente la clave del tipo de turno). */
    idPrefix: string;
}

/**
 * Importe de cada plus de un tipo de turno en la tarifa de un miembro (R-TAR-17).
 * El modo de calculo se define en el tipo de turno y aqui solo se muestra como texto.
 */
export function ExtrasFields({ options, unit, value, onChange, disabled = false, idPrefix }: ExtrasFieldsProps) {
    const normalized = normalizeWorklogOptions(options);
    if (normalized.length === 0) return null;
    const current = value ?? {};

    function update(option: string, patch: Partial<ExtraFormEntry>) {
        const base: ExtraFormEntry = current[option] ?? { value: 0 };
        onChange({ ...current, [option]: { ...base, ...patch } });
    }

    return (
        <div className="space-y-2 rounded-md border p-3" data-testid={`extras-${idPrefix}`}>
            <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Pluses</p>
            {normalized.map((option) => {
                const entry = current[option.name] ?? { value: 0 };
                const inputId = `extra-${idPrefix}-${option.name}`;
                return (
                    <div key={option.name} className="flex flex-wrap items-center gap-3">
                        <Label htmlFor={inputId} className="min-w-24 flex-1 text-sm [overflow-wrap:anywhere]">{option.name} (€)</Label>
                        <Input
                            id={inputId}
                            type="number"
                            step="0.01"
                            min={0}
                            className="h-9 w-28"
                            disabled={disabled}
                            value={entry.value ?? ""}
                            onChange={(e) => update(option.name, { value: parseRateInputValue(e.target.value, "") as number | "" })}
                        />
                        <span className="text-xs text-muted-foreground">{perUnitLabel(unit, option.per_unit)}</span>
                    </div>
                );
            })}
        </div>
    );
}
