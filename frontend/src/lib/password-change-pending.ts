import type { User } from "@/lib/types";

/**
 * Indica si el cambio de contraseña obligatorio aplica al usuario actual.
 * R-ACC-107: el flag no rige en suplantacion (isImpersonated); en "ver como"
 * SI rige (#588).
 */
export function isPasswordChangePending(
    user: Pick<User, "mustChangePassword" | "isImpersonated"> | null | undefined
): boolean {
    return Boolean(user?.mustChangePassword && !user.isImpersonated);
}
