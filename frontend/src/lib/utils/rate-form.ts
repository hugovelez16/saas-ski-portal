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
