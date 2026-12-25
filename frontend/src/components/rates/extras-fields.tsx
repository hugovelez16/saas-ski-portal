"use client";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { parseRateInputValue, type ExtraFormEntry } from "@/lib/utils/rate-form";

interface ExtrasFieldsProps {
    /** Opciones (pluses) definidas en el tipo de turno. Sin opciones no se muestra nada. */
    options: string[] | null | undefined;
    value: Record<string, ExtraFormEntry> | undefined;
    onChange: (next: Record<string, ExtraFormEntry>) => void;
    disabled?: boolean;
    /** Prefijo para ids y data-testid (normalmente la clave del tipo de turno). */
    idPrefix: string;
}

/** Importe de cada plus de un tipo de turno en la tarifa de un miembro (R-TAR-17). */
export function ExtrasFields({ options, value, onChange, disabled = false, idPrefix }: ExtrasFieldsProps) {
    if (!options || options.length === 0) return null;
    const current = value ?? {};

    function update(option: string, patch: Partial<ExtraFormEntry>) {
        const base: ExtraFormEntry = current[option] ?? { value: 0, per_unit: false };
        onChange({ ...current, [option]: { ...base, ...patch } });
    }

    return (
        <div className="space-y-2 rounded-md border p-3" data-testid={`extras-${idPrefix}`}>
            <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Pluses</p>
            {options.map((option) => {
                const entry = current[option] ?? { value: 0, per_unit: false };
                const inputId = `extra-${idPrefix}-${option}`;
                return (
                    <div key={option} className="flex flex-wrap items-center gap-3">
                        <Label htmlFor={inputId} className="min-w-24 flex-1 text-sm">{option} (€)</Label>
                        <Input
                            id={inputId}
                            type="number"
                            step="0.01"
                            min={0}
                            className="h-9 w-28"
                            disabled={disabled}
                            value={entry.value ?? ""}
                            onChange={(e) => update(option, { value: parseRateInputValue(e.target.value, "") as number | "" })}
                        />
                        <div className="flex items-center gap-2">
                            <Switch
                                id={`${inputId}-per-unit`}
                                aria-label={`${option} por unidad`}
                                checked={entry.per_unit}
                                disabled={disabled}
                                onCheckedChange={(checked) => update(option, { per_unit: checked })}
                            />
                            <Label htmlFor={`${inputId}-per-unit`} className="text-xs text-muted-foreground">Por unidad</Label>
                        </div>
                    </div>
                );
            })}
        </div>
    );
}
