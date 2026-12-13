import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, cleanup } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Issue #96 (F1), criterio 6: PushSettings gestiona la suscripcion del dispositivo.
// El modulo de API se mockea; los globales del navegador (Notification,
// navigator.serviceWorker, PushManager) se simulan por test.

const pushApi = vi.hoisted(() => ({
  getVapidPublicKey: vi.fn(),
  subscribePush: vi.fn(),
  listPushSubscriptions: vi.fn(),
  deletePushSubscription: vi.fn(),
  sendTestPush: vi.fn(),
}));

vi.mock("@/lib/api/push", () => pushApi);

import { PushSettings } from "@/components/push/push-settings";

const STORAGE_KEY = "push_subscription_id";
const VAPID_KEY = "dGVzdC12YXBpZC1rZXk";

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

// Quita un global para simular un navegador que no lo expone (p. ej. http sin localhost).
function ocultarGlobal(target: object, key: string) {
  const original = Object.getOwnPropertyDescriptor(target, key);
  if (original) {
    delete (target as Record<string, unknown>)[key];
  }
  restores.push(() => {
    if (original) {
      Object.defineProperty(target, key, original);
    }
  });
}

function makeSubscription(endpoint: string) {
  const keys = { p256dh: btoa(crypto.randomUUID()), auth: btoa(crypto.randomUUID()) };
  return {
    endpoint,
    toJSON: () => ({ endpoint, keys }),
    getKey: (name: "p256dh" | "auth") => new TextEncoder().encode(keys[name]).buffer,
    unsubscribe: vi.fn().mockResolvedValue(true),
  };
}

interface BrowserOptions {
  permission: "default" | "granted" | "denied";
  activeSubscription?: ReturnType<typeof makeSubscription> | null;
  requestResult?: "granted" | "denied" | "default";
  // Issue #318: por defecto contexto seguro (jsdom no define isSecureContext).
  secure?: boolean;
}

// Simula el navegador: permiso de notificaciones, service worker y PushManager.
function setBrowser({
  permission,
  activeSubscription = null,
  requestResult = "granted",
  secure = true,
}: BrowserOptions) {
  const newSubscription = makeSubscription(`https://push.example/${crypto.randomUUID()}`);
  const pushManager = {
    getSubscription: vi.fn().mockResolvedValue(activeSubscription),
    subscribe: vi.fn().mockResolvedValue(newSubscription),
  };
  const registration = { pushManager, showNotification: vi.fn() };
  // Espia sobre el acceso a navigator.serviceWorker.ready (solo debe leerse en contexto seguro).
  const readySpy = vi.fn(() => Promise.resolve(registration));

  const notification = {
    permission,
    requestPermission: vi.fn(async () => {
      notification.permission = requestResult;
      return requestResult;
    }),
  };

  defineGlobal(window, "Notification", notification);
  defineGlobal(window, "PushManager", function PushManager() {});
  defineGlobal(window, "isSecureContext", secure);
  defineGlobal(navigator, "serviceWorker", {
    get ready() {
      return readySpy();
    },
    getRegistration: vi.fn().mockResolvedValue(registration),
    register: vi.fn().mockResolvedValue(registration),
  });

  return { notification, pushManager, newSubscription, readySpy };
}

function renderSettings() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <PushSettings />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  pushApi.getVapidPublicKey.mockResolvedValue(VAPID_KEY);
  pushApi.listPushSubscriptions.mockResolvedValue([]);
});

afterEach(() => {
  cleanup();
  while (restores.length) {
    restores.pop()?.();
  }
});

describe("PushSettings", () => {
  it("sin permiso de notificaciones muestra Activar y no suscribe", async () => {
    // Issue #96, criterio 6: sin permiso se ofrece el boton Activar
    setBrowser({ permission: "default" });

    renderSettings();

    expect(await screen.findByRole("button", { name: /activar/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /enviar prueba/i })).not.toBeInTheDocument();
    expect(pushApi.subscribePush).not.toHaveBeenCalled();
  });

  it("al activar pide permiso, suscribe con la clave VAPID y guarda el id devuelto", async () => {
    // Issue #96, criterio 6: Activar pide permiso, suscribe y llama a subscribePush
    const subscriptionId = crypto.randomUUID();
    pushApi.subscribePush.mockResolvedValue({ id: subscriptionId });
    const { notification, pushManager, newSubscription } = setBrowser({ permission: "default" });

    renderSettings();
    fireEvent.click(await screen.findByRole("button", { name: /activar/i }));

    await waitFor(() => {
      expect(pushApi.subscribePush).toHaveBeenCalledTimes(1);
    });
    expect(notification.requestPermission).toHaveBeenCalledTimes(1);
    expect(pushApi.getVapidPublicKey).toHaveBeenCalled();
    expect(pushManager.subscribe).toHaveBeenCalledWith(
      expect.objectContaining({ userVisibleOnly: true }),
    );
    expect(pushApi.subscribePush).toHaveBeenCalledWith({
      endpoint: newSubscription.endpoint,
      p256dh: expect.any(String),
      auth: expect.any(String),
    });
    expect(localStorage.getItem(STORAGE_KEY)).toBe(subscriptionId);
  });

  it("si el usuario deniega el permiso no suscribe ni guarda id", async () => {
    // Issue #96, criterio 6: sin permiso concedido no hay suscripcion en el servidor
    const { pushManager } = setBrowser({ permission: "default", requestResult: "denied" });

    renderSettings();
    fireEvent.click(await screen.findByRole("button", { name: /activar/i }));

    await waitFor(() => {
      expect(screen.queryByRole("button", { name: /activar/i })).toBeInTheDocument();
    });
    expect(pushManager.subscribe).not.toHaveBeenCalled();
    expect(pushApi.subscribePush).not.toHaveBeenCalled();
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it("si subscribePush falla no guarda el id de suscripcion", async () => {
    // Issue #96, criterio 6: error del backend al suscribir no deja id local
    pushApi.subscribePush.mockRejectedValue(new Error("Network Error"));
    setBrowser({ permission: "default" });

    renderSettings();
    fireEvent.click(await screen.findByRole("button", { name: /activar/i }));

    await waitFor(() => {
      expect(pushApi.subscribePush).toHaveBeenCalledTimes(1);
    });
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it("con suscripcion activa muestra Enviar prueba y llama a sendTestPush", async () => {
    // Issue #96, criterio 6: con suscripcion activa el boton Enviar prueba llama a sendTestPush
    pushApi.sendTestPush.mockResolvedValue({ sent: 1, failed: 0 });
    // Issue #441: con la lista vacia el componente re-registra el dispositivo; el registro debe salir bien.
    pushApi.subscribePush.mockResolvedValue({ id: crypto.randomUUID() });
    setBrowser({
      permission: "granted",
      activeSubscription: makeSubscription("https://push.example/activa"),
    });

    renderSettings();
    fireEvent.click(await screen.findByRole("button", { name: /enviar prueba/i }));

    await waitFor(() => {
      expect(pushApi.sendTestPush).toHaveBeenCalledTimes(1);
    });
    expect(screen.queryByRole("button", { name: /activar/i })).not.toBeInTheDocument();
  });

  it("lista los dispositivos y borra uno con deletePushSubscription", async () => {
    // Issue #96, criterio 6: la lista permite dar de baja un dispositivo
    const firstId = crypto.randomUUID();
    const secondId = crypto.randomUUID();
    pushApi.listPushSubscriptions.mockResolvedValue([
      { id: firstId, createdAt: "2026-12-01T10:00:00" },
      { id: secondId, createdAt: "2026-12-02T10:00:00" },
    ]);
    pushApi.deletePushSubscription.mockResolvedValue(undefined);
    setBrowser({
      permission: "granted",
      activeSubscription: makeSubscription("https://push.example/activa"),
    });

    renderSettings();
    const deleteButtons = await screen.findAllByRole("button", { name: /eliminar|borrar/i });
    expect(deleteButtons).toHaveLength(2);

    fireEvent.click(deleteButtons[0]);

    await waitFor(() => {
      expect(pushApi.deletePushSubscription).toHaveBeenCalledWith(firstId);
    });
    expect(pushApi.deletePushSubscription).toHaveBeenCalledTimes(1);
  });

  it("un userAgent largo sin espacios se trunca, la fila admite encogerse y el boton conserva 44 px", async () => {
    // Issue #368: a 390 px un userAgent sin espacios no debe ensanchar la pagina; el texto se
    // trunca, el <li> puede encogerse (min-w-0) y el boton de borrar no se comprime (shrink-0, 44 px)
    const userAgentLargo = "A".repeat(200);
    pushApi.listPushSubscriptions.mockResolvedValue([
      { id: crypto.randomUUID(), userAgent: userAgentLargo, createdAt: "2026-12-01T10:00:00" },
    ]);
    setBrowser({
      permission: "granted",
      activeSubscription: makeSubscription("https://push.example/activa"),
    });

    renderSettings();
    const texto = await screen.findByText(userAgentLargo);
    expect(texto).toHaveClass("truncate");

    const fila = texto.closest("li");
    expect(fila).not.toBeNull();
    expect(fila).toHaveClass("min-w-0");

    const boton = screen.getByRole("button", { name: "Eliminar dispositivo" });
    expect(boton).toHaveClass("shrink-0", "min-h-11", "min-w-11");
  });

  it("sin contexto seguro muestra el aviso HTTPS y no consulta serviceWorker.ready", async () => {
    // Issue #318: sin HTTPS no hay service worker; no se ofrece Activar ni se espera ready
    const { readySpy } = setBrowser({ permission: "default", secure: false });

    renderSettings();

    expect(await screen.findByText("Las notificaciones necesitan HTTPS")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /activar/i })).not.toBeInTheDocument();
    expect(readySpy).not.toHaveBeenCalled();
  });

  it("en http sin localhost (APIs push ausentes) muestra el aviso HTTPS y no el de no soportado", async () => {
    // Issue #318: en contexto no seguro el navegador no expone serviceWorker, PushManager ni Notification
    ocultarGlobal(window, "Notification");
    ocultarGlobal(window, "PushManager");
    ocultarGlobal(navigator, "serviceWorker");
    defineGlobal(window, "isSecureContext", false);

    renderSettings();

    expect(await screen.findByText("Las notificaciones necesitan HTTPS")).toBeInTheDocument();
    expect(
      screen.queryByText("Este navegador no admite notificaciones push."),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /activar/i })).not.toBeInTheDocument();
  });

  it("navegador suscrito y lista sin ese dispositivo: vuelve a registrar la suscripcion en el servidor", async () => {
    // Issue #441: suscripcion huerfana (el navegador la tiene, el servidor no). Se re-registra
    // con las claves de la suscripcion del navegador, sin crear otra ni pedir la clave VAPID.
    const subscriptionId = crypto.randomUUID();
    pushApi.subscribePush.mockResolvedValue({ id: subscriptionId });
    const activa = makeSubscription("https://push.example/activa");
    const { pushManager } = setBrowser({ permission: "granted", activeSubscription: activa });

    renderSettings();

    await waitFor(() => {
      expect(pushApi.subscribePush).toHaveBeenCalledTimes(1);
    });
    const claves = activa.toJSON().keys;
    expect(pushApi.subscribePush).toHaveBeenCalledWith({
      endpoint: "https://push.example/activa",
      p256dh: claves.p256dh,
      auth: claves.auth,
    });
    expect(pushManager.subscribe).not.toHaveBeenCalled();
    expect(pushApi.getVapidPublicKey).not.toHaveBeenCalled();
    await waitFor(() => {
      expect(localStorage.getItem(STORAGE_KEY)).toBe(subscriptionId);
    });
    await waitFor(() => {
      expect(pushApi.listPushSubscriptions.mock.calls.length).toBeGreaterThanOrEqual(2);
    });
  });

  it("navegador suscrito con un id guardado que ya no esta en la lista: vuelve a registrar", async () => {
    // Issue #441: el id local es obsoleto (el servidor lo borro). Se trata como huerfana.
    const idObsoleto = crypto.randomUUID();
    localStorage.setItem(STORAGE_KEY, idObsoleto);
    pushApi.listPushSubscriptions.mockResolvedValue([
      { id: crypto.randomUUID(), createdAt: "2026-12-01T10:00:00" },
    ]);
    pushApi.subscribePush.mockResolvedValue({ id: crypto.randomUUID() });
    setBrowser({
      permission: "granted",
      activeSubscription: makeSubscription("https://push.example/activa"),
    });

    renderSettings();

    await waitFor(() => {
      expect(pushApi.subscribePush).toHaveBeenCalledTimes(1);
    });
  });

  it("navegador suscrito y el servidor tiene el id guardado: no vuelve a suscribir", async () => {
    // Issue #441: si el servidor conoce este dispositivo no hay re-registro
    const subscriptionId = crypto.randomUUID();
    localStorage.setItem(STORAGE_KEY, subscriptionId);
    pushApi.listPushSubscriptions.mockResolvedValue([
      { id: subscriptionId, createdAt: "2026-12-01T10:00:00" },
    ]);
    setBrowser({
      permission: "granted",
      activeSubscription: makeSubscription("https://push.example/activa"),
    });

    renderSettings();

    expect(await screen.findByRole("button", { name: /eliminar dispositivo/i })).toBeInTheDocument();
    expect(pushApi.subscribePush).not.toHaveBeenCalled();
    expect(localStorage.getItem(STORAGE_KEY)).toBe(subscriptionId);
  });

  it("si el re-registro falla muestra Activar, no guarda id y Activar vuelve a funcionar", async () => {
    // Issue #441: un fallo al re-registrar no puede dejar el perfil sin forma de activar
    const segundoId = crypto.randomUUID();
    pushApi.subscribePush
      .mockRejectedValueOnce(new Error("Network Error"))
      .mockResolvedValueOnce({ id: segundoId });
    const { pushManager } = setBrowser({
      permission: "granted",
      activeSubscription: makeSubscription("https://push.example/activa"),
    });

    renderSettings();

    await waitFor(() => {
      expect(pushApi.subscribePush).toHaveBeenCalledTimes(1);
    });
    const activar = await screen.findByRole("button", { name: /activar/i });
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();

    fireEvent.click(activar);

    await waitFor(() => {
      expect(pushApi.subscribePush).toHaveBeenCalledTimes(2);
    });
    expect(pushManager.subscribe).toHaveBeenCalledTimes(1);
    expect(localStorage.getItem(STORAGE_KEY)).toBe(segundoId);
  });

  it("mientras la lista del servidor carga no decide ni vuelve a suscribir", async () => {
    // Issue #441: sin la lista no se sabe si el id existe en el servidor; no se actua todavia
    let resolverLista: (valor: unknown[]) => void = () => undefined;
    pushApi.listPushSubscriptions.mockReturnValue(
      new Promise((resolve) => {
        resolverLista = resolve;
      }),
    );
    setBrowser({
      permission: "granted",
      activeSubscription: makeSubscription("https://push.example/activa"),
    });

    renderSettings();

    expect(await screen.findByText("Cargando dispositivos...")).toBeInTheDocument();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(pushApi.subscribePush).not.toHaveBeenCalled();

    resolverLista([]);
  });
});
