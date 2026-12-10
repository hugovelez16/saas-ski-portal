import {
    DEFAULT_HELP,
    HELP_CONTENT,
    type HelpEntry,
    type HelpEntryDef,
    type HelpRole,
} from "./content";

export type { HelpRole } from "./content";
export * from "./tutorial";

export interface HelpContent extends HelpEntry {
    /** true cuando la ruta no tiene entrada propia y se usa el contenido por defecto. */
    isDefault: boolean;
}

/** Rutas normalizadas con entrada propia. */
export const HELP_ROUTES: readonly string[] = Object.keys(HELP_CONTENT);

const DYNAMIC_SEGMENT = /^\[.+\]$/;

// Plantillas con segmentos dinamicos, para casar rutas reales (`/admin/users/42`).
const DYNAMIC_TEMPLATES = HELP_ROUTES.filter((route) =>
    route.split("/").some((segment) => DYNAMIC_SEGMENT.test(segment)),
).map((route) => route.split("/"));

/**
 * Normaliza una ruta: quita query, hash y barra final, y sustituye los
 * segmentos dinamicos por su marcador (`/admin/companies/abc` -> `/admin/companies/[companyId]`).
 */
export function normalizeRoute(pathname: string): string {
    const clean = pathname.split(/[?#]/)[0] || "/";
    const trimmed = clean.length > 1 ? clean.replace(/\/+$/, "") : clean;
    const parts = trimmed.split("/");

    for (const template of DYNAMIC_TEMPLATES) {
        if (template.length !== parts.length) continue;
        const matches = template.every(
            (segment, i) => DYNAMIC_SEGMENT.test(segment) || segment === parts[i],
        );
        if (matches) return template.join("/");
    }
    return trimmed;
}

interface HelpUser {
    activeRole?: string | null;
    isPlatformAdmin?: boolean;
    role?: string;
}

/** Rol de ayuda segun el contexto activo; null si no hay usuario o rol reconocible. */
export function resolveHelpRole(user: HelpUser | null | undefined): HelpRole | null {
    if (!user) return null;
    if (user.activeRole === "manager" || user.activeRole === "worker") {
        return user.activeRole;
    }
    if (user.isPlatformAdmin || user.role === "admin") return "admin";
    return null;
}

function isRoleVariants(def: HelpEntryDef): def is Record<HelpRole, HelpEntry> {
    return !("title" in def);
}

/** Contenido de ayuda para una ruta y un rol; cae al contenido por defecto si no hay entrada. */
export function getHelpContent(pathname: string, role: HelpRole | null): HelpContent {
    const def = HELP_CONTENT[normalizeRoute(pathname)];
    if (!def) return { ...DEFAULT_HELP, isDefault: true };

    if (isRoleVariants(def)) {
        // Sin rol reconocible, la variante menos privilegiada.
        return { ...def[role ?? "worker"], isDefault: false };
    }
    return { ...def, isDefault: false };
}
