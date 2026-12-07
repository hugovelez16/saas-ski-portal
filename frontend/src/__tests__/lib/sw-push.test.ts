import { describe, it, expect, vi, beforeEach } from "vitest";
import { readFileSync } from "node:fs";
import path from "node:path";

// Issue #96 (F1), criterio 7: manejadores push y notificationclick de public/sw.js.
// sw.js es un script clasico de service worker: se evalua con un `self` simulado
// que captura los addEventListener y expone registration y clients.

type Listener = (event: any) => void;

const SW_PATH = path.resolve(__dirname, "../../../public/sw.js");

interface LoadedWorker {
  listeners: Record<string, Listener[]>;
  showNotification: ReturnType<typeof vi.fn>;
  openWindow: ReturnType<typeof vi.fn>;
}

function loadServiceWorker(): LoadedWorker {
  const listeners: Record<string, Listener[]> = {};
  const showNotification = vi.fn().mockResolvedValue(undefined);
  const openWindow = vi.fn().mockResolvedValue(null);
  const fakeSelf = {
    addEventListener: (type: string, fn: Listener) => {
      (listeners[type] ??= []).push(fn);
    },
    skipWaiting: vi.fn(),
    registration: { showNotification },
    clients: { claim: vi.fn().mockResolvedValue(undefined), openWindow },
  };
  const source = readFileSync(SW_PATH, "utf8");
  new Function("self", source)(fakeSelf);
  return { listeners, showNotification, openWindow };
}

// Dispara los listeners del tipo dado y espera a las promesas de waitUntil y a los microtasks.
async function dispatch(worker: LoadedWorker, type: string, event: Record<string, unknown>) {
  const pending: Promise<unknown>[] = [];
  const fullEvent = {
    ...event,
    waitUntil: (p: Promise<unknown>) => {
      pending.push(Promise.resolve(p));
    },
  };
  for (const fn of worker.listeners[type] ?? []) {
    fn(fullEvent);
  }
  await Promise.all(pending);
  await new Promise((resolve) => setTimeout(resolve, 0));
  return fullEvent;
}

function pushEvent(payload: unknown) {
  return { data: { json: () => payload } };
}

function clickEvent(data: unknown) {
  return { notification: { close: vi.fn(), data } };
}

describe("sw.js push", () => {
  let worker: LoadedWorker;

  beforeEach(() => {
    worker = loadServiceWorker();
  });

  it("registra un listener de push", () => {
    // Issue #96, criterio 7: el SW escucha el evento push
    expect(worker.listeners.push?.length ?? 0).toBeGreaterThan(0);
  });

  it("muestra la notificacion con title, body y data.url del JSON recibido", async () => {
    // Issue #96, criterio 7: showNotification usa el payload del servidor
    await dispatch(
      worker,
      "push",
      pushEvent({ title: "Reserva confirmada", body: "Tu clase es manana", data: { url: "/profile" } }),
    );

    expect(worker.showNotification).toHaveBeenCalledTimes(1);
    expect(worker.showNotification).toHaveBeenCalledWith(
      "Reserva confirmada",
      expect.objectContaining({
        body: "Tu clase es manana",
        data: expect.objectContaining({ url: "/profile" }),
      }),
    );
  });

  it("muestra la notificacion aunque el payload no traiga url", async () => {
    // Issue #96, criterio 7: url opcional en el payload
    await dispatch(worker, "push", pushEvent({ title: "Aviso", body: "Sin enlace" }));

    expect(worker.showNotification).toHaveBeenCalledWith(
      "Aviso",
      expect.objectContaining({ body: "Sin enlace" }),
    );
  });
});

describe("sw.js notificationclick", () => {
  let worker: LoadedWorker;

  beforeEach(() => {
    worker = loadServiceWorker();
  });

  it("cierra la notificacion pulsada", async () => {
    // Issue #96, criterio 7: notificationclick cierra la notificacion
    const event = clickEvent({ url: "/profile" });
    await dispatch(worker, "notificationclick", event);

    expect(event.notification.close).toHaveBeenCalledTimes(1);
  });

  it("abre una ruta relativa del propio origen", async () => {
    // Issue #96, criterio 7: ruta relativa interna se abre tal cual
    await dispatch(worker, "notificationclick", clickEvent({ url: "/profile" }));

    expect(worker.openWindow).toHaveBeenCalledWith("/profile");
  });

  it("conserva la query de una ruta relativa interna", async () => {
    // Issue #96, criterio 7: ruta relativa con query sigue siendo interna
    await dispatch(worker, "notificationclick", clickEvent({ url: "/dashboard?fecha=2026-12-07" }));

    expect(worker.openWindow).toHaveBeenCalledWith("/dashboard?fecha=2026-12-07");
  });

  it("no abre una URL absoluta de otro sitio y abre /", async () => {
    // Issue #96, criterio 7: URL absoluta externa se descarta
    await dispatch(worker, "notificationclick", clickEvent({ url: "https://otro-sitio.example/x" }));

    expect(worker.openWindow).toHaveBeenCalledTimes(1);
    expect(worker.openWindow).toHaveBeenCalledWith("/");
    expect(worker.openWindow).not.toHaveBeenCalledWith("https://otro-sitio.example/x");
  });

  it("no abre una URL protocol-relative y abre /", async () => {
    // Issue #96, criterio 7: "//host" sale del origen y se descarta
    await dispatch(worker, "notificationclick", clickEvent({ url: "//otro-sitio.example" }));

    expect(worker.openWindow).toHaveBeenCalledTimes(1);
    expect(worker.openWindow).toHaveBeenCalledWith("/");
    expect(worker.openWindow).not.toHaveBeenCalledWith("//otro-sitio.example");
  });

  it("no abre una barra invertida que el navegador normaliza a protocol-relative", async () => {
    // Issue #96, criterio 7: "/\otro" no es ruta interna (los navegadores la leen como "//")
    await dispatch(worker, "notificationclick", clickEvent({ url: "/\\otro-sitio.example" }));

    expect(worker.openWindow).toHaveBeenCalledWith("/");
    expect(worker.openWindow).not.toHaveBeenCalledWith("/\\otro-sitio.example");
  });

  it("no abre esquemas no http y abre /", async () => {
    // Issue #96, criterio 7: javascript: y similares se descartan
    await dispatch(worker, "notificationclick", clickEvent({ url: "javascript:alert(1)" }));

    expect(worker.openWindow).toHaveBeenCalledWith("/");
  });

  it("abre / cuando la notificacion no trae data", async () => {
    // Issue #96, criterio 7: sin url en data se abre la raiz
    await dispatch(worker, "notificationclick", clickEvent(undefined));

    expect(worker.openWindow).toHaveBeenCalledWith("/");
  });
});
