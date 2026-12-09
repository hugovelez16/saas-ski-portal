import { describe, it, expect, vi, afterEach } from "vitest";
import { render, waitFor, cleanup } from "@testing-library/react";

// Issue #318: el service worker de push se registra al cargar la aplicacion,
// solo en contextos seguros y sin romper la pagina si el registro falla.
// Los globales del navegador (serviceWorker, isSecureContext) se simulan por test.

import { SwRegister } from "@/components/push/sw-register";

const restores: Array<() => void> = [];

function defineGlobal(target: object, key: string, value: unknown) {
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

function removeGlobal(target: object, key: string) {
  const original = Object.getOwnPropertyDescriptor(target, key);
  if (original) {
    delete (target as Record<string, unknown>)[key];
    restores.push(() => Object.defineProperty(target, key, original));
  }
}

function setServiceWorker(register: ReturnType<typeof vi.fn>) {
  defineGlobal(navigator, "serviceWorker", { register });
}

afterEach(() => {
  cleanup();
  while (restores.length) {
    restores.pop()?.();
  }
});

describe("SwRegister", () => {
  it("en contexto seguro registra /sw.js con scope / una sola vez", async () => {
    // Issue #318: registro del service worker en contexto seguro
    const register = vi.fn().mockResolvedValue({});
    defineGlobal(window, "isSecureContext", true);
    setServiceWorker(register);

    render(<SwRegister />);

    await waitFor(() => {
      expect(register).toHaveBeenCalledTimes(1);
    });
    expect(register).toHaveBeenCalledWith("/sw.js", { scope: "/" });
  });

  it("sin contexto seguro no registra el service worker", async () => {
    // Issue #318: los service workers solo funcionan en HTTPS o localhost
    const register = vi.fn().mockResolvedValue({});
    defineGlobal(window, "isSecureContext", false);
    setServiceWorker(register);

    render(<SwRegister />);

    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(register).not.toHaveBeenCalled();
  });

  it("sin soporte de serviceWorker no lanza y no registra", async () => {
    // Issue #318: navegadores sin service worker no deben romper la pagina
    defineGlobal(window, "isSecureContext", true);
    removeGlobal(navigator, "serviceWorker");
    expect("serviceWorker" in navigator).toBe(false);

    const { container } = render(<SwRegister />);

    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(container.firstChild).toBeNull();
  });

  it("si register rechaza no lanza ni deja una promesa sin capturar", async () => {
    // Issue #318: un fallo de registro se captura en el componente
    const register = vi.fn().mockRejectedValue(new Error("registro rechazado"));
    defineGlobal(window, "isSecureContext", true);
    setServiceWorker(register);

    const { container } = render(<SwRegister />);

    await waitFor(() => {
      expect(register).toHaveBeenCalledTimes(1);
    });
    // Deja vaciar la cola de microtareas: un rechazo sin capturar fallaria el test.
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(container.firstChild).toBeNull();
  });
});
