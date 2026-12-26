import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { useEffect } from "react";
import { act, render, waitFor } from "@testing-library/react";
import { UserProfile } from "@/lib/types";
import { getRecordingBlocked, resetRecordingSession } from "@/lib/posthog";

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
