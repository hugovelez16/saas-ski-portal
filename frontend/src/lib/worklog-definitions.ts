// Issue #338: solo los tipos de turno activos de la empresa se pueden seleccionar al crear turnos.
// R-EMP-41: un tipo desactivado deja de salir al crear; los turnos antiguos lo conservan.

interface WorklogDefinition {
    is_active?: boolean;
    unit?: string;
    label?: string;
    [key: string]: unknown;
}

type WorklogDefinitionMap = Record<string, WorklogDefinition | null | undefined>;

/**
 * Devuelve las definiciones de turno activas. Una definicion sin `is_active` cuenta como activa.
 * `editingType` conserva el tipo original de un turno que se edita aunque ya este desactivado.
 * Sin definiciones devuelve {} (no hay fallback a "particular").
 */
export function getActiveWorklogDefinitions(
    defs: WorklogDefinitionMap | null | undefined,
    editingType?: string,
): WorklogDefinitionMap {
    const filtered: WorklogDefinitionMap = {};
    if (!defs) return filtered;
    for (const [key, def] of Object.entries(defs)) {
        if (def?.is_active !== false || key === editingType) {
            filtered[key] = def;
        }
    }
    return filtered;
}

/** true si la empresa tiene al menos un tipo de turno activo. */
export function hasActiveWorklogTypes(defs: WorklogDefinitionMap | null | undefined): boolean {
    return Object.keys(getActiveWorklogDefinitions(defs)).length > 0;
}

/** true si la empresa tiene al menos un tipo de turno activo con unidad `hours`. */
export function hasActiveHoursWorklogType(defs: WorklogDefinitionMap | null | undefined): boolean {
    const active = getActiveWorklogDefinitions(defs);
    return Object.values(active).some((def) => def?.unit === "hours");
}

/** Plus de un tipo de turno: nombre y modo de calculo (`per_unit` true = por unidad, false = fijo por turno). */
export interface WorklogOption {
    name: string;
    per_unit: boolean;
}

/**
 * Normaliza las `options` de un tipo de turno. La API puede devolver cadenas (formato antiguo)
 * u objetos `{ name, per_unit }`. Una cadena se toma como fija (`per_unit` false); un objeto
 * solo es por unidad si `per_unit === true`. Se ignora lo que no tenga un nombre no vacio.
 */
export function normalizeWorklogOptions(options: unknown): WorklogOption[] {
    if (!Array.isArray(options)) return [];
    const result: WorklogOption[] = [];
    for (const item of options) {
        if (typeof item === "string") {
            if (item.trim() !== "") result.push({ name: item, per_unit: false });
            continue;
        }
        if (item && typeof item === "object") {
            const name = (item as { name?: unknown }).name;
            if (typeof name === "string" && name.trim() !== "") {
                result.push({ name, per_unit: (item as { per_unit?: unknown }).per_unit === true });
            }
        }
    }
    return result;
}

/**
 * Etiqueta visible de un tipo de turno. Usa el `label` de la definicion de la empresa; si no hay,
 * humaniza la clave ("clases_surf" -> "Clases surf"). Sin clave devuelve cadena vacia.
 */
export function getWorklogTypeLabel(defs: WorklogDefinitionMap | null | undefined, key?: string): string {
    if (!key) return "";
    const label = defs?.[key]?.label;
    if (typeof label === "string" && label.trim() !== "") return label.trim();
    const humanized = key.replace(/_/g, " ").trim();
    return humanized.charAt(0).toUpperCase() + humanized.slice(1);
}

/** Texto visible del modo de calculo de un plus, segun la unidad del tipo de turno. */
export function perUnitLabel(unit: string | undefined, perUnit: boolean): string {
    if (!perUnit) return "Fijo por turno";
    if (unit === "hours") return "Por hora";
    if (unit === "days") return "Por día";
    return "Por unidad";
}
