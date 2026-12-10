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
