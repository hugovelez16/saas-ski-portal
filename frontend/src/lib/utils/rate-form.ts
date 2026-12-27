import type { TaxOverrides } from "@/components/admin/tax-overrides-fields";
import { normalizeWorklogOptions } from "@/lib/worklog-definitions";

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

/**
 * Valor de un plus en el formulario: solo el importe (texto o numero mientras se edita).
 * El modo de calculo (fijo o por unidad) pertenece a la opcion del tipo de turno, no a la tarifa.
 */
export interface ExtraFormEntry {
    value: number | "";
}

/** Pluses del formulario: tipo de turno -> nombre de la opcion -> valor. */
export type ExtrasFormValues = Record<string, Record<string, ExtraFormEntry>>;

type RatesConfigLike = Record<string, any> | null | undefined;
/** `options` llega como cadenas (formato antiguo) u objetos `{ name, per_unit }`; se normaliza al leer. */
type DefinitionsLike = Record<string, { label?: unknown; options?: unknown } | undefined> | null | undefined;

/**
 * Construye los valores iniciales de los pluses: una entrada por cada opcion
 * de cada tipo de turno, con el importe guardado en `extras` del miembro o 0.
 */
export function buildExtrasFormValues(
    definitions: DefinitionsLike,
    ratesConfig: RatesConfigLike
): ExtrasFormValues {
    const result: ExtrasFormValues = {};
    for (const [key, def] of Object.entries(definitions || {})) {
        const options = normalizeWorklogOptions(def?.options);
        if (options.length === 0) continue;
        const stored = ratesConfig?.[key]?.extras;
        result[key] = {};
        for (const option of options) {
            const entry = stored && typeof stored === "object" ? stored[option.name] : undefined;
            result[key][option.name] = {
                value: Number(entry?.value) || 0,
            };
        }
    }
    return result;
}

/**
 * Pluses sin importe (0, vacio o ausente) en el formulario de tarifas.
 * Devuelve "<etiqueta del tipo o clave>: <nombre del plus>" en orden de definiciones.
 */
export function findExtrasWithoutAmount(
    definitions: DefinitionsLike,
    extras: ExtrasFormValues | undefined
): string[] {
    const pending: string[] = [];
    for (const [key, def] of Object.entries(definitions || {})) {
        const label = typeof def?.label === "string" && def.label ? def.label : key;
        for (const option of normalizeWorklogOptions(def?.options)) {
            const value = Number(extras?.[key]?.[option.name]?.value) || 0;
            if (value === 0) {
                pending.push(`${label}: ${option.name}`);
            }
        }
    }
    return pending;
}

/**
 * Construye la entrada de tarifa de un tipo de turno conservando lo que el
 * miembro ya tenia (en particular `extras`). Los pluses del formulario se
 * superponen a los existentes; un plus sin valor y sin existir antes no se escribe.
 * Los extras se escriben solo con `value`: se quita `per_unit` tambien de los previos.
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
    const extras: Record<string, any> = {};
    for (const [option, stored] of Object.entries(existingExtras)) {
        if (stored && typeof stored === "object") {
            const copy: Record<string, any> = { ...stored };
            delete copy.per_unit;
            extras[option] = copy;
        } else {
            extras[option] = stored;
        }
    }
    for (const [option, entry] of Object.entries(formExtras || {})) {
        const value = Number(entry.value) || 0;
        if (value === 0 && !(option in existingExtras)) continue;
        extras[option] = { value };
    }
    return {
        ...(existingEntry || {}),
        base_rate: baseRate,
        tax_overrides: taxOverrides,
        extras,
    };
}
