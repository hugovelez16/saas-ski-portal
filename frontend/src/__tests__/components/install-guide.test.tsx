import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, fireEvent, cleanup } from "@testing-library/react";
import { InstallGuide } from "@/components/push/install-guide";

// Issue #95, contrato B: InstallGuide decide que mostrar segun el entorno
// del navegador (globales mockeados: userAgent, navigator.standalone,
// matchMedia('(display-mode: standalone)'), Notification.permission).

const UA_IPHONE_SAFARI =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1";
const UA_IPHONE_CHROME =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/124.0.6367.54 Mobile/15E148 Safari/604.1";
const UA_ANDROID_CHROME =
  "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36";
const UA_DESKTOP_CHROME =
  "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36";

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
  permission?: "default" | "granted" | "denied";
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

  defineOn(window, "Notification", { permission: opts.permission ?? "default" });
}

afterEach(() => {
  cleanup();
  while (restores.length > 0) {
    restores.pop()?.();
  }
});

const IPHONE_NOT_INSTALLED = {
  ua: UA_IPHONE_SAFARI,
  platform: "iPhone",
  standalone: false,
  displayModeStandalone: false,
  permission: "default" as const,
};

describe("InstallGuide - iPhone Safari sin instalar", () => {
  it("muestra la guia de instalacion y los pasos de pantalla de inicio", () => {
    // Issue #95, B: iPhone Safari sin instalar
    setEnv(IPHONE_NOT_INSTALLED);
    render(<InstallGuide />);
    expect(screen.getByText("Instala la aplicación en tu iPhone")).toBeInTheDocument();
    expect(screen.getByText("Añadir a pantalla de inicio")).toBeInTheDocument();
  });

  it("no muestra el boton Activar notificaciones", () => {
    // Issue #95, B: sin instalar no se puede pedir permiso
    setEnv(IPHONE_NOT_INSTALLED);
    render(<InstallGuide />);
    expect(
      screen.queryByRole("button", { name: "Activar notificaciones" }),
    ).not.toBeInTheDocument();
  });
});

describe("InstallGuide - iPhone Safari instalada", () => {
  it("muestra el boton Activar notificaciones", () => {
    // Issue #95, B: standalone en iOS
    setEnv({ ...IPHONE_NOT_INSTALLED, standalone: true });
    render(<InstallGuide />);
    expect(
      screen.getByRole("button", { name: "Activar notificaciones" }),
    ).toBeInTheDocument();
  });

  it("al pulsar el boton llama a onRequestPermission", () => {
    // Issue #95, B: callback de permiso
    setEnv({ ...IPHONE_NOT_INSTALLED, standalone: true });
    const onRequestPermission = vi.fn();
    render(<InstallGuide onRequestPermission={onRequestPermission} />);
    fireEvent.click(screen.getByRole("button", { name: "Activar notificaciones" }));
    expect(onRequestPermission).toHaveBeenCalledTimes(1);
  });

  it("no muestra la guia de instalacion", () => {
    // Issue #95, B: ya instalada, no se repiten los pasos
    setEnv({ ...IPHONE_NOT_INSTALLED, standalone: true });
    render(<InstallGuide />);
    expect(screen.queryByText("Instala la aplicación en tu iPhone")).not.toBeInTheDocument();
  });
});

describe("InstallGuide - Android y escritorio", () => {
  it("Android Chrome muestra el boton Activar notificaciones", () => {
    // Issue #95, B: resto de plataformas
    setEnv({
      ua: UA_ANDROID_CHROME,
      platform: "Linux armv8l",
      standalone: undefined,
      displayModeStandalone: false,
      permission: "default",
    });
    render(<InstallGuide />);
    expect(
      screen.getByRole("button", { name: "Activar notificaciones" }),
    ).toBeInTheDocument();
  });

  it("escritorio Chrome muestra el boton Activar notificaciones", () => {
    // Issue #95, B: resto de plataformas
    setEnv({
      ua: UA_DESKTOP_CHROME,
      platform: "Linux x86_64",
      standalone: undefined,
      displayModeStandalone: false,
      permission: "default",
    });
    render(<InstallGuide />);
    expect(
      screen.getByRole("button", { name: "Activar notificaciones" }),
    ).toBeInTheDocument();
  });
});

describe("InstallGuide - permiso denegado", () => {
  it.each([
    ["escritorio Chrome", { ua: UA_DESKTOP_CHROME, platform: "Linux x86_64" }],
    ["Android Chrome", { ua: UA_ANDROID_CHROME, platform: "Linux armv8l" }],
    [
      "iPhone Safari instalada",
      { ua: UA_IPHONE_SAFARI, platform: "iPhone", standalone: true },
    ],
  ])("%s con permiso denegado muestra el aviso y no el boton", (_name, base) => {
    // Issue #95, B: denegado tiene prioridad en cualquier plataforma
    setEnv({ ...base, permission: "denied", displayModeStandalone: false });
    render(<InstallGuide />);
    expect(screen.getByText("Notificaciones bloqueadas")).toBeInTheDocument();
    expect(screen.getByText("Cómo reactivarlas")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Activar notificaciones" }),
    ).not.toBeInTheDocument();
  });

  it("iPhone sin instalar con permiso denegado muestra el aviso (prioridad sobre la guia iOS)", () => {
    // Issue #95, B: prioridad denegado > iOS sin instalar
    setEnv({ ...IPHONE_NOT_INSTALLED, permission: "denied" });
    render(<InstallGuide />);
    expect(screen.getByText("Notificaciones bloqueadas")).toBeInTheDocument();
    expect(screen.queryByText("Instala la aplicación en tu iPhone")).not.toBeInTheDocument();
  });

  it("Chrome en iOS con permiso denegado muestra el aviso (prioridad sobre otro navegador)", () => {
    // Issue #95, B: prioridad denegado > iOS otro navegador
    setEnv({
      ua: UA_IPHONE_CHROME,
      platform: "iPhone",
      standalone: false,
      permission: "denied",
    });
    render(<InstallGuide />);
    expect(screen.getByText("Notificaciones bloqueadas")).toBeInTheDocument();
    expect(screen.queryByText("Abre esta página en Safari")).not.toBeInTheDocument();
  });
});

describe("InstallGuide - Chrome en iOS", () => {
  it("muestra el aviso para abrir en Safari sin boton ni pasos de instalacion", () => {
    // Issue #95, B: iOS con CriOS
    setEnv({
      ua: UA_IPHONE_CHROME,
      platform: "iPhone",
      standalone: false,
      permission: "default",
    });
    render(<InstallGuide />);
    expect(screen.getByText("Abre esta página en Safari")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Activar notificaciones" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByText("Añadir a pantalla de inicio")).not.toBeInTheDocument();
  });
});
