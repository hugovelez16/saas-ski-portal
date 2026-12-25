import type { TaxOverrides } from "@/components/admin/tax-overrides-fields";

/**
 * Convierte el texto de un input numerico de tarifa a numero cuando es valido,
 * para mantener coherencia de tipos con los valores iniciales del formulario
 * y permitir que react-hook-form detecte la vuelta al valor original.
 */
export function parseRateInputValue(
    raw: string,
    emptyValue: "" | undefined = ""
): number | string | undefined {
    if (raw === "") return emptyValue;
    const parsed = Number(raw);
    return Number.isNaN(parsed) ? raw : parsed;
}

/**
 * Normaliza los overrides de impuestos al cambiar en el formulario:
 * elimina claves de empresa con valor null/undefined (vacio) para que
 * revertir un campo de empresa al vacio devuelva el formulario a estado limpio,
 * conservando las claves propias del usuario aunque sean null mientras edita.
 */
export function normalizeTaxOverridesChange(
    next: TaxOverrides,
    companyTaxConfig: Record<string, number> | null | undefined
): TaxOverrides {
    const companyKeys = new Set(Object.keys(companyTaxConfig || {}));
    const normalized: TaxOverrides = {};

    for (const [key, val] of Object.entries(next)) {
        if (companyKeys.has(key) && (val === null || val === undefined)) {
            continue;
        }
        normalized[key] = val;
    }

    return normalized;
}

/** Valor de un plus en el formulario: importe (texto o numero mientras se edita) y modo por unidad. */
export interface ExtraFormEntry {
    value: number | "";
    per_unit: boolean;
}

/** Pluses del formulario: tipo de turno -> nombre de la opcion -> valor. */
export type ExtrasFormValues = Record<string, Record<string, ExtraFormEntry>>;

type RatesConfigLike = Record<string, any> | null | undefined;
type DefinitionsLike = Record<string, { options?: string[] | null } | undefined> | null | undefined;

/**
 * Construye los valores iniciales de los pluses: una entrada por cada `option`
 * de cada tipo de turno, con el valor guardado en `extras` del miembro o 0.
 */
export function buildExtrasFormValues(
    definitions: DefinitionsLike,
    ratesConfig: RatesConfigLike
): ExtrasFormValues {
    const result: ExtrasFormValues = {};
    for (const [key, def] of Object.entries(definitions || {})) {
        const options = def?.options ?? [];
        if (options.length === 0) continue;
        const stored = ratesConfig?.[key]?.extras;
        result[key] = {};
        for (const option of options) {
            const entry = stored && typeof stored === "object" ? stored[option] : undefined;
            result[key][option] = {
                value: Number(entry?.value) || 0,
                per_unit: entry?.per_unit === true,
            };
        }
    }
    return result;
}

/**
 * Construye la entrada de tarifa de un tipo de turno conservando lo que el
 * miembro ya tenia (en particular `extras`). Los pluses del formulario se
 * superponen a los existentes; un plus sin valor y sin existir antes no se escribe.
 */
export function buildRateEntry(params: {
    existingEntry?: Record<string, any> | null;
    baseRate: number;
    taxOverrides: Record<string, number | null>;
    formExtras?: Record<string, ExtraFormEntry> | null;
}): Record<string, any> {
    const { existingEntry, baseRate, taxOverrides, formExtras } = params;
    const existingExtras =
        existingEntry && typeof existingEntry.extras === "object" && existingEntry.extras !== null
            ? (existingEntry.extras as Record<string, any>)
            : {};
    const extras: Record<string, any> = { ...existingExtras };
    for (const [option, entry] of Object.entries(formExtras || {})) {
        const value = Number(entry.value) || 0;
        const perUnit = entry.per_unit === true;
        if (value === 0 && !perUnit && !(option in existingExtras)) continue;
        extras[option] = { value, per_unit: perUnit };
    }
    return {
        ...(existingEntry || {}),
        base_rate: baseRate,
        tax_overrides: taxOverrides,
        extras,
    };
}
