// Pista de sesion: cookie no sensible que fija el backend para que la raiz sepa si hay sesion. No lleva datos del usuario.
export const SESSION_HINT_COOKIE = "session_hint";

export function hasSessionHint(value?: string): boolean {
    return value === "1";
}

export function clearSessionHint(): void {
    if (typeof document === "undefined") return;
    document.cookie = `${SESSION_HINT_COOKIE}=; Max-Age=0; Path=/`;
}
