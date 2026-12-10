import type { PlanLimitInfo } from "@/lib/api/v2/types";

const PLAN_LIMIT_CODES = new Set<string>(["plan_limit_confirmation_required", "plan_hard_limit"]);

/**
 * Extrae el payload `plan_limit` de un 409 de superacion de plan (confirmacion o limite duro).
 * Devuelve null para cualquier otro error, incluidos los 409 de planes personalizados que solo traen `detail`.
 */
export function getPlanLimitFromError(error: unknown): PlanLimitInfo | null {
    const response = (error as { response?: { status?: number; data?: { plan_limit?: unknown } } })?.response;
    if (response?.status !== 409) return null;
    const planLimit = response.data?.plan_limit;
    if (!planLimit || typeof planLimit !== "object") return null;
    const code = (planLimit as { code?: unknown }).code;
    if (typeof code !== "string" || !PLAN_LIMIT_CODES.has(code)) return null;
    return planLimit as PlanLimitInfo;
}
