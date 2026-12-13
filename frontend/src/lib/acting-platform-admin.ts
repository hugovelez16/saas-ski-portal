import type { UserProfile } from "@/lib/types";

/** Administrador de plataforma (`users.role = admin`), este o no en "ver como". */
export function isPlatformAdminUser(u: UserProfile | null | undefined): boolean {
  return Boolean(u?.isPlatformAdmin || u?.role === 'admin');
}

// PA actuando como PA: en 'ver como' (R-ACC-48) se comporta como el rol elegido.
export function isActingPlatformAdmin(u: UserProfile | null | undefined): boolean {
  return isPlatformAdminUser(u) && !u?.viewAs;
}
