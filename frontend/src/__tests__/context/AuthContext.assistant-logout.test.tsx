import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, waitFor, act } from "@testing-library/react";

// Issue #622: al cerrar sesion se borra la conversacion del asistente guardada en sessionStorage.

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
import { ASSISTANT_STORAGE_KEY } from "@/lib/assistant-conversation";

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

describe("AuthContext logout y conversacion del asistente", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    sessionStorage.clear();
    vi.mocked(api.get).mockResolvedValue({ data: mockUser });
    vi.mocked(api.post).mockResolvedValue({ data: {} });
  });

  it("al cerrar sesion borra la conversacion del asistente guardada", async () => {
    // Issue #622: la conversacion no sobrevive al logout en la misma pestana
    sessionStorage.setItem(ASSISTANT_STORAGE_KEY, "conversacion guardada");

    const ref = await renderAndGetLogout();
    await act(async () => {
      await ref.logout?.();
    });

    expect(sessionStorage.getItem(ASSISTANT_STORAGE_KEY)).toBeNull();
  });
});
