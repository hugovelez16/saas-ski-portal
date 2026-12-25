// Atributo que marca datos privados: las grabaciones enmascaran su texto y el de sus descendientes.
export const SENSITIVE_ATTR = "data-sensitive";

// Rutas donde no se graba la sesion (formularios de credenciales, perfil y administracion).
const EXCLUDED_RECORDING_PATHS = [
  "/login",
  "/register",
  "/forgot-password",
  "/reset-password",
  "/verify-email",
  "/force-change-password",
  "/profile",
  "/admin",
  // /invitations/accept lleva token en la URL.
  "/invitations/accept",
];

const MASKED_ATTRIBUTES = ["title", "aria-label", "alt", "placeholder"];

// Quita query y hash de las URL capturadas (red y eventos Meta): pueden llevar tokens.
export function stripRequestUrl<T extends { name?: string }>(request: T): T {
  if (!request.name) {
    return request;
  }
  return { ...request, name: request.name.split(/[?#]/)[0] };
}

// Enmascara los atributos con texto visible de los elementos marcados (o dentro de uno marcado).
export function maskSensitiveAttribute(name: string, value: string, element?: Element): string {
  if (MASKED_ATTRIBUTES.includes(name) && element?.closest(`[${SENSITIVE_ATTR}]`)) {
    return "***";
  }
  return value;
}

export function isRecordingExcluded(pathname: string): boolean {
  return EXCLUDED_RECORDING_PATHS.some(
    (p) => pathname === p || pathname.startsWith(p + "/"),
  );
}
