const PLAN_NAMES: Record<string, string> = {
    pista_verde: "Pista Verde",
    pista_azul: "Pista Azul",
    pista_roja: "Pista Roja",
};

/** Nombre legible del plan comercial; un plan personalizado se muestra tal cual. */
export const planLabel = (plan: string): string => PLAN_NAMES[plan] ?? plan;
