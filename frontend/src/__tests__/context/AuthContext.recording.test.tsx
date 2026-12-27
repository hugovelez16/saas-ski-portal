import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { useEffect } from "react";
import { act, render, waitFor } from "@testing-library/react";
import { UserProfile } from "@/lib/types";
import posthog from "posthog-js";
import {
  announceImpersonationStarted,
  getRecordingBlocked,
  resetRecordingSession,
} from "@/lib/posthog";

// #481: el estado de la sesion de grabacion lo fija AuthProvider segun la sesion suplantada.
vi.mock("@/lib/session-hint", () => ({
  SESSION_HINT_COOKIE: "session_hint",
  hasSessionHint: vi.fn(),
  clearSessionHint: vi.fn(),
}));

vi.mock("posthog-js", () => ({
  default: {
    init: vi.fn(),
    identify: vi.fn(),
    reset: vi.fn(),
    __loaded: false,
  },
}));

vi.mock("posthog-js/react", () => ({
  PostHogProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

vi.mock("@/lib/api", () => {
  return {
    default: {
      get: vi.fn(),
      post: vi.fn(),
    },
    setAuthToken: vi.fn(),
    setSessionExpiredHandler: vi.fn(),
  };
});

vi.mock("next/navigation", () => ({
  useRouter: vi.fn(() => ({
    push: vi.fn(),
  })),
}));

import { AuthProvider, useAuth } from "@/context/AuthContext";
import api from "@/lib/api";

const usuario = (over: Partial<UserProfile> = {}): UserProfile => ({
  id: "u1",
  email: "a@b.c",
  firstName: "A",
  lastName: "B",
  role: "user",
  isActive: true,
  isManager: false,
  activeCompanyId: "c1",
  activeRole: "worker",
  createdAt: "2026-01-01T00:00:00",
  ...over,
});

const TestComponent = () => {
  const auth = useAuth();
  return <div data-testid="loading">{auth.loading ? "loading" : "ready"}</div>;
};

describe("AuthContext: estado de grabacion (#481)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetRecordingSession();
  });

  afterEach(() => {
    resetRecordingSession();
  });

  // #481: mientras /v2/me no ha respondido la sesion no esta resuelta y la grabacion sigue bloqueada.
  it("bloquea la grabacion mientras la sesion se esta resolviendo", () => {
    vi.mocked(api.get).mockReturnValue(new Promise(() => {}));

    render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    );

    expect(getRecordingBlocked()).toBe(true);
  });

  // #481: una sesion suplantada no se graba.
  it("bloquea la grabacion para un usuario suplantado", async () => {
    vi.mocked(api.get).mockResolvedValue({
      data: usuario({ isImpersonated: true }),
    });

    const { getByTestId } = render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(getByTestId("loading").textContent).toBe("ready");
    });
    expect(getRecordingBlocked()).toBe(true);
  });

  // #481: una sesion normal queda habilitada para grabar.
  it("permite la grabacion para un usuario normal", async () => {
    vi.mocked(api.get).mockResolvedValue({
      data: usuario(),
    });

    const { getByTestId } = render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(getByTestId("loading").textContent).toBe("ready");
    });
    expect(getRecordingBlocked()).toBe(false);
  });

  // #481 revision: un fallo de /v2/me distinto de 401 no prueba que la sesion sea normal.
  it.each([500, 429])("deja la sesion sin resolver tras un error %i de /v2/me", async (status) => {
    vi.mocked(api.get).mockRejectedValue({ response: { status } });
    vi.spyOn(console, "error").mockImplementation(() => {});

    const { getByTestId } = render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(getByTestId("loading").textContent).toBe("ready");
    });
    expect(getRecordingBlocked()).toBe(true);
  });

  // #481 revision: un 401 (visitante sin sesion) sigue resolviendo como sesion no suplantada.
  it("resuelve como no suplantada tras un 401 de /v2/me", async () => {
    vi.mocked(api.get).mockRejectedValue({ response: { status: 401 } });

    const { getByTestId } = render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(getByTestId("loading").textContent).toBe("ready");
    });
    expect(getRecordingBlocked()).toBe(false);
  });

  // #481 revision: una comprobacion posterior con exito vuelve a resolver la sesion.
  it("resuelve la sesion tras un error y una comprobacion posterior correcta", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.mocked(api.get).mockRejectedValueOnce({ response: { status: 500 } });

    const captura: { auth: ReturnType<typeof useAuth> | null } = { auth: null };
    const Captura = () => {
      const auth = useAuth();
      useEffect(() => {
        captura.auth = auth;
      });
      return <div data-testid="loading">{auth.loading ? "loading" : "ready"}</div>;
    };

    const { getByTestId } = render(
      <AuthProvider>
        <Captura />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(getByTestId("loading").textContent).toBe("ready");
    });
    expect(getRecordingBlocked()).toBe(true);

    vi.mocked(api.get).mockResolvedValueOnce({ data: usuario() });
    await act(async () => {
      await captura.auth?.checkAuth();
    });

    expect(getRecordingBlocked()).toBe(false);
  });
});

// #509: canal falso con el mismo nombre que el de lib/posthog: entrega el aviso a los demas canales abiertos.
const canalesAbiertos = new Set<CanalFalso>();

class CanalFalso {
  readonly name: string;
  onmessage: ((event: { data: unknown }) => void) | null = null;

  constructor(name: string) {
    this.name = name;
    canalesAbiertos.add(this);
  }

  postMessage(data: unknown) {
    canalesAbiertos.forEach((canal) => {
      if (canal !== this && canal.name === this.name) {
        canal.onmessage?.({ data });
      }
    });
  }

  close() {
    canalesAbiertos.delete(this);
  }
}

// Mock de /v2/me controlado por la llamada; la empresa activa responde siempre.
const mockApiMe = (me: () => Promise<{ data: unknown }>) => {
  vi.mocked(api.get).mockImplementation((url: string) => {
    if (url === "/v2/me") return me();
    if (/^\/v2\/companies\/.+$/.test(url)) {
      return Promise.resolve({ data: { name: "Escuela Uno", is_managed: true } });
    }
    return Promise.reject(new Error(`URL no mockeada: ${url}`));
  });
};

describe("AuthContext: sesion suplantada y PostHog (#509)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetRecordingSession();
    canalesAbiertos.clear();
    Object.defineProperty(posthog, "__loaded", {
      value: true,
      writable: true,
      configurable: true,
    });
    vi.stubEnv("NEXT_PUBLIC_POSTHOG_KEY", "phc_test");
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
    Reflect.deleteProperty(document, "visibilityState");
    canalesAbiertos.clear();
    resetRecordingSession();
    Object.defineProperty(posthog, "__loaded", {
      value: false,
      writable: true,
      configurable: true,
    });
  });

  // Control positivo: un usuario normal si se identifica; el caso suplantado se compara con el mismo tiempo de espera.
  it("identifica en PostHog a un usuario normal (#509)", async () => {
    mockApiMe(() => Promise.resolve({ data: usuario() }));

    render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(posthog.identify).toHaveBeenCalledWith("u1", expect.objectContaining({ role: "user" }));
    });
  });

  // Una sesion suplantada no se identifica: el identificador de la persona no llega a PostHog.
  it("no identifica en PostHog a un usuario suplantado (#509)", async () => {
    mockApiMe(() => Promise.resolve({ data: usuario({ isImpersonated: true }) }));

    const { getByTestId } = render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(getByTestId("loading").textContent).toBe("ready");
    });
    expect(getRecordingBlocked()).toBe(true);
    expect(posthog.identify).not.toHaveBeenCalled();
  });

  // Otra pestana inicia una suplantacion (cookies compartidas): esta pestana deja de grabar.
  it("bloquea la grabacion cuando otra pestana anuncia una suplantacion (#509)", async () => {
    vi.stubGlobal("BroadcastChannel", CanalFalso);
    mockApiMe(() => Promise.resolve({ data: usuario() }));

    const { getByTestId } = render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(getByTestId("loading").textContent).toBe("ready");
    });
    expect(getRecordingBlocked()).toBe(false);

    act(() => {
      announceImpersonationStarted();
    });

    expect(getRecordingBlocked()).toBe(true);
  });

  // Al recuperar el foco se revalida la sesion: si /v2/me indica suplantacion, la grabacion se bloquea.
  it("bloquea la grabacion al recuperar el foco si /v2/me indica suplantacion (#509)", async () => {
    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
    const me = vi
      .fn<() => Promise<{ data: unknown }>>()
      .mockResolvedValueOnce({ data: usuario() })
      .mockResolvedValueOnce({ data: { is_impersonated: true } });
    mockApiMe(me);

    const { getByTestId } = render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(getByTestId("loading").textContent).toBe("ready");
    });
    expect(getRecordingBlocked()).toBe(false);

    await act(async () => {
      window.dispatchEvent(new Event("focus"));
    });

    await waitFor(() => {
      expect(getRecordingBlocked()).toBe(true);
    });
    expect(me).toHaveBeenCalledTimes(2);
  });

  // Con la pestana oculta el foco no dispara la revalidacion: no se pide /v2/me.
  it("no revalida la sesion al recibir foco con la pestana oculta (#509)", async () => {
    Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true });
    const me = vi.fn(() => Promise.resolve({ data: usuario() }));
    mockApiMe(me);

    const { getByTestId } = render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(getByTestId("loading").textContent).toBe("ready");
    });
    expect(me).toHaveBeenCalledTimes(1);

    await act(async () => {
      window.dispatchEvent(new Event("focus"));
    });

    expect(me).toHaveBeenCalledTimes(1);
    expect(getRecordingBlocked()).toBe(false);
  });

  // Un fallo de red o 500 en la revalidacion no decide nada: la sesion no pasa a suplantada.
  it("mantiene el estado tras un error en la revalidacion por foco (#509)", async () => {
    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
    vi.spyOn(console, "error").mockImplementation(() => {});
    const me = vi
      .fn<() => Promise<{ data: unknown }>>()
      .mockResolvedValueOnce({ data: usuario() })
      .mockRejectedValueOnce({ response: { status: 500 } });
    mockApiMe(me);

    const { getByTestId } = render(
      <AuthProvider>
        <TestComponent />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(getByTestId("loading").textContent).toBe("ready");
    });

    await act(async () => {
      window.dispatchEvent(new Event("focus"));
    });

    await waitFor(() => {
      expect(me).toHaveBeenCalledTimes(2);
    });
    expect(getRecordingBlocked()).toBe(false);
  });
});
