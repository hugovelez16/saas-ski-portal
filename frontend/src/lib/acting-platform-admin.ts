import type { UserProfile } from "@/lib/types";

/** Administrador de plataforma (`users.role = admin`). */
export function isPlatformAdminUser(u: UserProfile | null | undefined): boolean {
  return Boolean(u?.isPlatformAdmin || u?.role === 'admin');
}
