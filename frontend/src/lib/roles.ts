// Issue #491: los roles se muestran con su etiqueta en espanol; la clave interna nunca llega a la pantalla.

const ROLE_LABELS: Record<string, string> = {
    worker: "Trabajador",
    manager: "Gestor",
    admin: "Administrador",
    company_admin: "Administrador",
};

/** Etiqueta visible de un rol. Sin distinguir mayusculas. Rol desconocido o vacio: cadena vacia. */
export function getRoleLabel(role?: string): string {
    if (!role) return "";
    return ROLE_LABELS[role.trim().toLowerCase()] ?? "";
}
