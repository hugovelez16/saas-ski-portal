import { describe, it, expect, vi, afterEach } from "vitest";
import { detectPushEnvironment } from "@/lib/push-platform";
import type { PushPermission } from "@/lib/push-platform";

// Issue #95, contrato A: detectPushEnvironment() clasifica plataforma,
// estado de instalacion (standalone) y permiso de notificaciones.

const UA_IPHONE_SAFARI =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1";
const UA_IPHONE_CHROME =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/124.0.6367.54 Mobile/15E148 Safari/604.1";
const UA_IPHONE_FIREFOX =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) FxiOS/125.0 Mobile/15E148 Safari/605.1.15";
const UA_IPHONE_EDGE =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) EdgiOS/124.0 Mobile/15E148 Safari/605.1.15";
const UA_IPAD_SAFARI_DESKTOP_MODE =
  "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15";
const UA_ANDROID_CHROME =
  "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36";
const UA_DESKTOP_CHROME =
  "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36";

// Guarda el descriptor original de cada propiedad y lo restaura en afterEach.
const restores: Array<() => void> = [];

function defineOn(target: object, key: string, value: unknown) {
  const original = Object.getOwnPropertyDescriptor(target, key);
  Object.defineProperty(target, key, { configurable: true, writable: true, value });
  restores.push(() => {
    if (original) {
      Object.defineProperty(target, key, original);
    } else {
      delete (target as Record<string, unknown>)[key];
    }
  });
}

function hideOn(target: object, key: string) {
  const original = Object.getOwnPropertyDescriptor(target, key);
  if (!original) return;
  delete (target as Record<string, unknown>)[key];
  restores.push(() => Object.defineProperty(target, key, original));
}

interface EnvOptions {
  ua: string;
  platform?: string;
  maxTouchPoints?: number;
  standalone?: boolean;
  displayModeStandalone?: boolean;
  permission?: PushPermission | "absent";
}

function setEnv(opts: EnvOptions) {
  defineOn(navigator, "userAgent", opts.ua);
  defineOn(navigator, "platform", opts.platform ?? "");
  defineOn(navigator, "maxTouchPoints", opts.maxTouchPoints ?? 0);
  if (opts.standalone === undefined) {
    hideOn(navigator, "standalone");
  } else {
    defineOn(navigator, "standalone", opts.standalone);
  }

  const matches = opts.displayModeStandalone === true;
  defineOn(window, "matchMedia", (query: string) => ({
    matches: query === "(display-mode: standalone)" && matches,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }));

  if (opts.permission === undefined || opts.permission === "absent") {
    hideOn(window, "Notification");
  } else {
    defineOn(window, "Notification", { permission: opts.permission });
  }
}

afterEach(() => {
  while (restores.length > 0) {
    restores.pop()?.();
  }
});

describe("detectPushEnvironment - plataforma", () => {
  it("iPhone Safari sin instalar -> ios-safari, installed=false", () => {
    // Issue #95, A: iOS con Safari
    setEnv({ ua: UA_IPHONE_SAFARI, platform: "iPhone", standalone: false, permission: "default" });
    expect(detectPushEnvironment()).toEqual({
      platform: "ios-safari",
      installed: false,
      permission: "default",
    });
  });

  it("iPhone Chrome (CriOS) -> ios-other-browser", () => {
    // Issue #95, A: en iOS, CriOS indica otro navegador
    setEnv({ ua: UA_IPHONE_CHROME, platform: "iPhone", standalone: false, permission: "default" });
    expect(detectPushEnvironment().platform).toBe("ios-other-browser");
  });

  it("iPhone Firefox (FxiOS) -> ios-other-browser", () => {
    // Issue #95, A: FxiOS es otro navegador en iOS
    setEnv({ ua: UA_IPHONE_FIREFOX, platform: "iPhone", standalone: false, permission: "default" });
    expect(detectPushEnvironment().platform).toBe("ios-other-browser");
  });

  it("iPhone Edge (EdgiOS) -> ios-other-browser", () => {
    // Issue #95, A: EdgiOS es otro navegador en iOS
    setEnv({ ua: UA_IPHONE_EDGE, platform: "iPhone", standalone: false, permission: "default" });
    expect(detectPushEnvironment().platform).toBe("ios-other-browser");
  });

  it("iPad moderno (platform MacIntel y maxTouchPoints > 1) -> ios-safari", () => {
    // Issue #95, A: iPad con UA de escritorio se detecta por touch points
    setEnv({
      ua: UA_IPAD_SAFARI_DESKTOP_MODE,
      platform: "MacIntel",
      maxTouchPoints: 5,
      standalone: false,
      permission: "default",
    });
    expect(detectPushEnvironment().platform).toBe("ios-safari");
  });

  it("Mac de escritorio (MacIntel sin touch points) -> desktop", () => {
    // Issue #95, A: MacIntel sin pantalla tactil no es iPad
    setEnv({
      ua: UA_IPAD_SAFARI_DESKTOP_MODE,
      platform: "MacIntel",
      maxTouchPoints: 0,
      permission: "default",
    });
    expect(detectPushEnvironment().platform).toBe("desktop");
  });

  it("Android Chrome -> android", () => {
    // Issue #95, A: UA con Android
    setEnv({ ua: UA_ANDROID_CHROME, platform: "Linux armv8l", permission: "default" });
    expect(detectPushEnvironment().platform).toBe("android");
  });

  it("escritorio Chrome -> desktop", () => {
    // Issue #95, A: resto de casos
    setEnv({ ua: UA_DESKTOP_CHROME, platform: "Linux x86_64", permission: "default" });
    expect(detectPushEnvironment().platform).toBe("desktop");
  });
});

describe("detectPushEnvironment - instalacion", () => {
  it("installed=true si navigator.standalone es true (iOS)", () => {
    // Issue #95, A: standalone de iOS
    setEnv({ ua: UA_IPHONE_SAFARI, platform: "iPhone", standalone: true, permission: "default" });
    expect(detectPushEnvironment().installed).toBe(true);
  });

  it("installed=true si display-mode standalone coincide (Android)", () => {
    // Issue #95, A: matchMedia('(display-mode: standalone)')
    setEnv({
      ua: UA_ANDROID_CHROME,
      platform: "Linux armv8l",
      displayModeStandalone: true,
      permission: "default",
    });
    expect(detectPushEnvironment().installed).toBe(true);
  });

  it("installed=false si ni standalone ni display-mode coinciden", () => {
    // Issue #95, A: sin instalar
    setEnv({
      ua: UA_ANDROID_CHROME,
      platform: "Linux armv8l",
      standalone: false,
      displayModeStandalone: false,
      permission: "default",
    });
    expect(detectPushEnvironment().installed).toBe(false);
  });
});

describe("detectPushEnvironment - permiso", () => {
  it.each<PushPermission>(["default", "granted", "denied"])(
    "permission refleja Notification.permission = %s",
    (permission) => {
      // Issue #95, A: permission = Notification.permission
      setEnv({ ua: UA_DESKTOP_CHROME, platform: "Linux x86_64", permission });
      expect(detectPushEnvironment().permission).toBe(permission);
    },
  );

  it("permission = unsupported si Notification no existe en window", () => {
    // Issue #95, A: sin API de Notification (p. ej. iOS sin instalar)
    setEnv({ ua: UA_IPHONE_SAFARI, platform: "iPhone", standalone: false, permission: "absent" });
    expect(detectPushEnvironment().permission).toBe("unsupported");
  });
});
