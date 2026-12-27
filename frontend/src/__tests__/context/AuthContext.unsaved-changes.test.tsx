import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";

// Issue #547: cerrar sesion, cambiar de contexto y dejar de suplantar piden confirmacion antes de llamar
// al backend cuando hay cambios sin guardar. El cierre por sesion caducada no la pide.

vi.mock("posthog-js", () => ({
  default: { init: vi.fn(), identify: vi.fn(), reset: vi.fn(), __loaded: true },
}));

vi.mock("@/lib/api", () => ({
  default: { get: vi.fn(), post: vi.fn() },
  setAuthToken: vi.fn(),
  setSessionExpiredHandler: vi.fn(),
}));

vi.mock("@/lib/api/push", () => ({ deletePushSubscription: vi.fn() }));

const authApi = vi.hoisted(() => ({
  devLoginV2: vi.fn(),
  loginWithPasswordV2: vi.fn(),
  logoutV2: vi.fn(),
  stopImpersonationV2: vi.fn(),
  switchScopeV2: vi.fn(),
  verify2faV2: vi.fn(),
}));
vi.mock("@/lib/api/v2/auth", () => authApi);

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

import { UnsavedChangesGuard } from "@/components/unsaved-changes-guard";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { useUnsavedChanges } from "@/hooks/use-unsaved-changes";
import api, { setSessionExpiredHandler } from "@/lib/api";

function Pantalla({ dirty }: { dirty: boolean }) {
  const { loading, logout, switchScope, stopImpersonation } = useAuth();
  useUnsavedChanges(dirty);
  if (loading) return null;
  return (
    <>
      <button onClick={() => void logout()}>Cerrar</button>
      <button onClick={() => void switchScope("c2")}>Cambiar</button>
      <button onClick={() => void stopImpersonation()}>Dejar</button>
    </>
  );
}

async function renderPantalla(dirty: boolean) {
  render(
    <AuthProvider>
      <UnsavedChangesGuard />
      <Pantalla dirty={dirty} />
    </AuthProvider>,
  );
  await screen.findByRole("button", { name: "Cerrar" });
}

const CASOS = [
  ["Cerrar", authApi.logoutV2],
  ["Cambiar", authApi.switchScopeV2],
  ["Dejar", authApi.stopImpersonationV2],
] as const;

beforeEach(() => {
  vi.clearAllMocks();
  // Ruta privada: en las publicas la sesion caducada solo limpia el estado.
  window.history.replaceState(null, "", "/profile");
  vi.mocked(api.get).mockResolvedValue({
    data: { id: crypto.randomUUID(), email: "a@b.c", role: "worker", activeCompanyId: "c1", isActive: true },
  });
  // Sin resolver: basta con saber si se ha llamado, sin ejecutar la navegacion posterior.
  CASOS.forEach(([, llamada]) => llamada.mockReturnValue(new Promise(() => {})));
});

describe("AuthContext con cambios sin guardar", () => {
  it.each(CASOS)("sin cambios '%s' llama al backend sin preguntar", async (nombre, llamada) => {
    await renderPantalla(false);
    fireEvent.click(screen.getByRole("button", { name: nombre }));
    await waitFor(() => expect(llamada).toHaveBeenCalledTimes(1));
    expect(screen.queryByText("Cambios sin guardar")).toBeNull();
  });

  it.each(CASOS)("con cambios '%s' no llama al backend hasta confirmar", async (nombre, llamada) => {
    await renderPantalla(true);
    fireEvent.click(screen.getByRole("button", { name: nombre }));

    const salir = await screen.findByRole("button", { name: "Salir sin guardar" });
    expect(llamada).not.toHaveBeenCalled();
    fireEvent.click(salir);
    await waitFor(() => expect(llamada).toHaveBeenCalledTimes(1));
  });

  it("la sesion caducada cierra sesion sin preguntar", async () => {
    await renderPantalla(true);
    const caducar = vi.mocked(setSessionExpiredHandler).mock.calls[0][0] as () => void;
    await act(async () => {
      caducar();
    });
    await waitFor(() => expect(authApi.logoutV2).toHaveBeenCalledTimes(1));
    expect(screen.queryByText("Cambios sin guardar")).toBeNull();
  });
});
