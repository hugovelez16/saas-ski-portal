import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, waitFor, act } from "@testing-library/react";

// Issue #96 (F1), criterio 6: al cerrar sesion se da de baja la suscripcion push
// del dispositivo actual, tolerando fallos, antes de limpiar la sesion.

vi.mock("posthog-js", () => ({
  default: { init: vi.fn(), identify: vi.fn(), reset: vi.fn(), __loaded: true },
}));

vi.mock("posthog-js/react", () => ({
  PostHogProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

vi.mock("@/lib/api", () => ({
  default: { get: vi.fn(), post: vi.fn() },
  setAuthToken: vi.fn(),
  setSessionExpiredHandler: vi.fn(),
}));

vi.mock("@/lib/api/push", () => ({
  getVapidPublicKey: vi.fn(),
  subscribePush: vi.fn(),
  listPushSubscriptions: vi.fn(),
  deletePushSubscription: vi.fn(),
  sendTestPush: vi.fn(),
}));

const routerPush = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: routerPush }),
}));

import { AuthProvider, useAuth } from "@/context/AuthContext";
import api from "@/lib/api";
import { deletePushSubscription } from "@/lib/api/push";

const STORAGE_KEY = "push_subscription_id";

const mockUser = {
  id: "u1",
  email: "a@b.c",
  firstName: "A",
  lastName: "B",
  role: "worker",
  activeCompanyId: "c1",
  isActive: true,
  createdAt: "2026-01-01T00:00:00",
};

async function renderAndGetLogout() {
  const ref: { logout: (() => void | Promise<void>) | null } = { logout: null };

  function Capture() {
    const auth = useAuth();
    if (!auth.loading) ref.logout = auth.logout;
    return null;
  }

  render(
    <AuthProvider>
      <Capture />
    </AuthProvider>,
  );

  await waitFor(() => {
    expect(ref.logout).not.toBeNull();
  });
  return ref;
}

describe("AuthContext logout y suscripcion push", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    sessionStorage.clear();
    vi.mocked(api.get).mockResolvedValue({ data: mockUser });
    vi.mocked(api.post).mockResolvedValue({ data: {} });
  });

  it("da de baja la suscripcion del dispositivo actual y borra el id local", async () => {
    // Issue #96, criterio 6: logout llama a deletePushSubscription con el id guardado
    const subscriptionId = crypto.randomUUID();
    localStorage.setItem(STORAGE_KEY, subscriptionId);
    vi.mocked(deletePushSubscription).mockResolvedValue(undefined);

    const ref = await renderAndGetLogout();
    await act(async () => {
      await ref.logout?.();
    });

    expect(deletePushSubscription).toHaveBeenCalledWith(subscriptionId);
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it("da de baja la suscripcion antes de cerrar la sesion en el servidor", async () => {
    // Issue #96, criterio 6: la baja necesita la sesion activa, va antes del logout
    localStorage.setItem(STORAGE_KEY, crypto.randomUUID());
    vi.mocked(deletePushSubscription).mockResolvedValue(undefined);

    const ref = await renderAndGetLogout();
    await act(async () => {
      await ref.logout?.();
    });

    const deleteOrder = vi.mocked(deletePushSubscription).mock.invocationCallOrder[0];
    const logoutCall = vi
      .mocked(api.post)
      .mock.calls.findIndex(([url]) => url === "/v2/auth/logout");
    expect(logoutCall).toBeGreaterThanOrEqual(0);
    const logoutOrder = vi.mocked(api.post).mock.invocationCallOrder[logoutCall];
    expect(deleteOrder).toBeLessThan(logoutOrder);
  });

  it("si la baja push falla, cierra igualmente la sesion", async () => {
    // Issue #96, criterio 6: un fallo al dar de baja no impide cerrar sesion
    localStorage.setItem(STORAGE_KEY, crypto.randomUUID());
    vi.mocked(deletePushSubscription).mockRejectedValue(new Error("Network Error"));

    const ref = await renderAndGetLogout();
    await act(async () => {
      await ref.logout?.();
    });

    expect(api.post).toHaveBeenCalledWith("/v2/auth/logout");
    expect(routerPush).toHaveBeenCalledWith("/login");
    expect(localStorage.getItem("token")).toBeNull();
  });

  it("sin suscripcion guardada no llama a deletePushSubscription", async () => {
    // Issue #96, criterio 6: sin id local no hay nada que dar de baja
    const ref = await renderAndGetLogout();
    await act(async () => {
      await ref.logout?.();
    });

    expect(deletePushSubscription).not.toHaveBeenCalled();
    expect(api.post).toHaveBeenCalledWith("/v2/auth/logout");
  });
});

// Issue #441: al cerrar sesion tambien se da de baja la suscripcion del navegador
// (navigator.serviceWorker.ready -> pushManager.getSubscription -> unsubscribe).
describe("AuthContext logout y suscripcion del navegador", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    sessionStorage.clear();
    vi.mocked(api.get).mockResolvedValue({ data: mockUser });
    vi.mocked(api.post).mockResolvedValue({ data: {} });
    vi.mocked(deletePushSubscription).mockResolvedValue(undefined);
  });

  afterEach(() => {
    Reflect.deleteProperty(navigator, "serviceWorker");
  });

  function definirServiceWorker(unsubscribe: ReturnType<typeof vi.fn>) {
    const registration = {
      pushManager: {
        getSubscription: vi
          .fn()
          .mockResolvedValue({ endpoint: "https://push.example/activa", unsubscribe }),
      },
    };
    Object.defineProperty(navigator, "serviceWorker", {
      configurable: true,
      value: { ready: Promise.resolve(registration) },
    });
  }

  it("al cerrar sesion da de baja tambien la suscripcion del navegador", async () => {
    // Issue #441: el logout quita la suscripcion del navegador, no solo la del servidor
    localStorage.setItem(STORAGE_KEY, crypto.randomUUID());
    const unsubscribe = vi.fn().mockResolvedValue(true);
    definirServiceWorker(unsubscribe);

    const ref = await renderAndGetLogout();
    await act(async () => {
      await ref.logout?.();
    });

    expect(unsubscribe).toHaveBeenCalledTimes(1);
    expect(api.post).toHaveBeenCalledWith("/v2/auth/logout");
  });

  it("sin service worker cierra igualmente la sesion y borra el id local", async () => {
    // Issue #441: un navegador sin serviceWorker no puede bloquear el cierre de sesion
    localStorage.setItem(STORAGE_KEY, crypto.randomUUID());
    Reflect.deleteProperty(navigator, "serviceWorker");

    const ref = await renderAndGetLogout();
    await act(async () => {
      await ref.logout?.();
    });

    expect(api.post).toHaveBeenCalledWith("/v2/auth/logout");
    expect(routerPush).toHaveBeenCalledWith("/login");
    expect(localStorage.getItem("token")).toBeNull();
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it("si unsubscribe del navegador lanza error, cierra igualmente la sesion", async () => {
    // Issue #441: un fallo al dar de baja la suscripcion del navegador no impide cerrar sesion
    localStorage.setItem(STORAGE_KEY, crypto.randomUUID());
    definirServiceWorker(vi.fn().mockRejectedValue(new Error("InvalidStateError")));

    const ref = await renderAndGetLogout();
    await act(async () => {
      await ref.logout?.();
    });

    expect(api.post).toHaveBeenCalledWith("/v2/auth/logout");
    expect(routerPush).toHaveBeenCalledWith("/login");
    expect(localStorage.getItem("token")).toBeNull();
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
  });
});
