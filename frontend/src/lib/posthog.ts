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
  // #493: tarifas y tipos de turno (datos salariales).
  "/my-rates",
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

// #481: estado de la sesion para la grabacion. null = sesion sin resolver; true = suplantada; false = normal.
let sesionSuplantada: boolean | null = null;
// #481: una vez una sesion suplantada se ha visto, la grabacion queda bloqueada hasta recargar la pagina.
let bloqueoSuplantacion = false;
const suscriptoresGrabacion = new Set<() => void>();

function bloqueoActual(): boolean {
  return bloqueoSuplantacion || sesionSuplantada !== false;
}

function cambiarSesionGrabacion(siguiente: boolean | null, siguienteBloqueo: boolean) {
  const antes = bloqueoActual();
  sesionSuplantada = siguiente;
  bloqueoSuplantacion = siguienteBloqueo;
  if (bloqueoActual() !== antes) {
    [...suscriptoresGrabacion].forEach((listener) => listener());
  }
}

// #481: lo llama AuthProvider con la sesion resuelta. Una sesion suplantada activa el bloqueo definitivo.
export function setRecordingSession(impersonated: boolean | null): void {
  cambiarSesionGrabacion(impersonated, bloqueoSuplantacion || impersonated === true);
}

// #481: true mientras la sesion no este resuelta o haya sido suplantada en esta carga de pagina.
export function getRecordingBlocked(): boolean {
  return bloqueoActual();
}

// #481: suscripcion para useSyncExternalStore. Funcion estable a nivel de modulo.
export function subscribeRecordingSession(listener: () => void): () => void {
  suscriptoresGrabacion.add(listener);
  return () => {
    suscriptoresGrabacion.delete(listener);
  };
}

// #481: solo para tests. Vuelve al estado inicial sin resolver y quita el bloqueo.
export function resetRecordingSession(): void {
  cambiarSesionGrabacion(null, false);
}

// #509: true si la sesion es o ha sido suplantada en esta carga de pagina. Sus eventos no se envian a PostHog.
export function isImpersonationSeen(): boolean {
  return bloqueoSuplantacion || sesionSuplantada === true;
}

const CANAL_SUPLANTACION = "impersonation-started";

// #509: la pestana que inicia una suplantacion avisa a las demas (cookies compartidas) para que dejen de grabar.
export function announceImpersonationStarted(): void {
  if (typeof BroadcastChannel === "undefined") return;
  const canal = new BroadcastChannel(CANAL_SUPLANTACION);
  canal.postMessage("started");
  canal.close();
}

// #509: escucha el aviso de otra pestana. Devuelve la funcion que cancela la escucha.
export function onImpersonationStartedElsewhere(listener: () => void): () => void {
  if (typeof BroadcastChannel === "undefined") return () => {};
  const canal = new BroadcastChannel(CANAL_SUPLANTACION);
  canal.onmessage = () => listener();
  return () => canal.close();
}
