// Issue #95: deteccion del entorno para las notificaciones push.
// Clasifica la plataforma, si la app esta instalada (modo standalone) y el
// permiso de notificaciones. Seguro en SSR: sin window devuelve valores neutros.

export type PushPlatform = "ios-safari" | "ios-other-browser" | "android" | "desktop";

export type PushPermission = "default" | "granted" | "denied" | "unsupported";

export interface PushEnvironment {
  platform: PushPlatform;
  installed: boolean;
  permission: PushPermission;
}

// Identificadores de navegadores que no son Safari dentro de iOS.
const IOS_OTHER_BROWSER_TOKENS = /CriOS|FxiOS|EdgiOS|OPiOS/;

function detectPlatform(ua: string, platform: string, maxTouchPoints: number): PushPlatform {
  // iPadOS con UA de escritorio se reconoce por platform MacIntel y pantalla tactil.
  const isIOS =
    /iPhone|iPad|iPod/.test(ua) || (platform === "MacIntel" && maxTouchPoints > 1);

  if (isIOS) {
    return IOS_OTHER_BROWSER_TOKENS.test(ua) ? "ios-other-browser" : "ios-safari";
  }
  if (/Android/.test(ua)) {
    return "android";
  }
  return "desktop";
}

function detectInstalled(): boolean {
  const standalone = (navigator as Navigator & { standalone?: boolean }).standalone;
  if (standalone === true) {
    return true;
  }
  if (typeof window.matchMedia !== "function") {
    return false;
  }
  return window.matchMedia("(display-mode: standalone)").matches;
}

function detectPermission(): PushPermission {
  if (typeof window.Notification === "undefined") {
    return "unsupported";
  }
  return window.Notification.permission as PushPermission;
}

export function detectPushEnvironment(): PushEnvironment {
  if (typeof window === "undefined" || typeof navigator === "undefined") {
    return { platform: "desktop", installed: false, permission: "unsupported" };
  }

  return {
    platform: detectPlatform(
      navigator.userAgent ?? "",
      navigator.platform ?? "",
      navigator.maxTouchPoints ?? 0,
    ),
    installed: detectInstalled(),
    permission: detectPermission(),
  };
}
