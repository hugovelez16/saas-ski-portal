import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import React from "react";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import ProfilePage from "@/app/(app)/profile/page";
import { UnsavedChangesGuard } from "@/components/unsaved-changes-guard";
import { updateMe, changePassword } from "@/lib/api/users";

// Issue #547, contrato 3: "Guardar datos" y "Actualizar contrasena" de la pagina de perfil.
// dirty = algun campo escrito. Deshabilitados sin cambios, habilitados con cambios, y de nuevo
// deshabilitados tras un guardado con exito. Aviso al salir con UnsavedChangesGuard.

const authState = vi.hoisted(() => ({
  user: null as Record<string, unknown> | null,
}));

const toastMock = vi.hoisted(() => vi.fn());

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: authState.user, checkAuth: vi.fn() }),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

vi.mock("@/hooks/use-toast", () => ({
  useToast: () => ({ toast: toastMock }),
}));

vi.mock("@/components/auth/two-factor-card", () => ({
  TwoFactorCard: () => null,
}));

vi.mock("@/components/push/push-preferences", () => ({
  PushPreferences: () => null,
}));

vi.mock("@/lib/api/settings", () => ({
  getUserRates: vi.fn(async () => []),
  updateUserRates: vi.fn(),
  getCompanies: vi.fn(async () => []),
}));

vi.mock("@/lib/api/companies", () => ({
  getCompany: vi.fn(async () => ({
    id: "company-1",
    name: "Escuela Norte",
    worklogDefinitions: {},
  })),
}));

vi.mock("@/lib/api/users", () => ({
  updateMe: vi.fn(),
  changePassword: vi.fn(),
  requestPasswordSetupEmail: vi.fn(),
}));

class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

function renderProfile() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <UnsavedChangesGuard />
      <ProfilePage />
    </QueryClientProvider>,
  );
}

function usuarioBase() {
  return {
    id: "user-1",
    email: "ana@test.com",
    firstName: "Ana",
    lastName: "Monitora",
    role: "worker",
    isActive: true,
    hasPassword: true,
    activeCompanyId: "company-1",
  };
}

beforeEach(() => {
  toastMock.mockReset();
  vi.mocked(updateMe).mockReset();
  vi.mocked(changePassword).mockReset();
  authState.user = usuarioBase();
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("ProfilePage: Guardar datos", () => {
  it("deshabilitado al cargar sin cambios", async () => {
    // Issue #547, contrato 3: sin cambios no se puede guardar los datos personales
    renderProfile();
    expect(await screen.findByRole("button", { name: "Guardar datos" })).toBeDisabled();
  });

  it("se habilita al escribir el nombre", async () => {
    // Issue #547, contrato 3: escribir un campo ensucia el formulario
    renderProfile();
    fireEvent.change(await screen.findByLabelText("Nombre", { exact: true }), { target: { value: "Ana Maria" } });
    expect(screen.getByRole("button", { name: "Guardar datos" })).toBeEnabled();
  });

  it("vuelve a deshabilitarse tras guardar con exito", async () => {
    // Issue #547, contrato 3: tras guardar, los valores del formulario pasan a ser la referencia
    vi.mocked(updateMe).mockResolvedValue({} as never);
    renderProfile();
    fireEvent.change(await screen.findByLabelText("Nombre", { exact: true }), { target: { value: "Ana Maria" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar datos" }));

    await waitFor(() => expect(toastMock).toHaveBeenCalledWith({ title: "Perfil actualizado" }));
    expect(screen.getByRole("button", { name: "Guardar datos" })).toBeDisabled();
  });

  it("con cambios sin guardar cancela beforeunload", async () => {
    // Issue #547, contrato 3: aviso al salir de la pagina de perfil con datos sin guardar
    renderProfile();
    fireEvent.change(await screen.findByLabelText("Nombre", { exact: true }), { target: { value: "Ana Maria" } });

    const evento = new Event("beforeunload", { cancelable: true });
    act(() => {
      window.dispatchEvent(evento);
    });
    expect(evento.defaultPrevented).toBe(true);
  });
});

describe("ProfilePage: Actualizar contrasena", () => {
  it("deshabilitado al cargar sin cambios", async () => {
    // Issue #547, contrato 3: sin campos escritos no se puede cambiar la contrasena
    renderProfile();
    expect(await screen.findByRole("button", { name: "Actualizar contraseña" })).toBeDisabled();
  });

  it("se habilita al escribir la nueva contrasena", async () => {
    // Issue #547, contrato 3: cualquier campo escrito cuenta como cambio
    renderProfile();
    fireEvent.change(await screen.findByLabelText("Nueva contraseña"), { target: { value: crypto.randomUUID() } });
    expect(screen.getByRole("button", { name: "Actualizar contraseña" })).toBeEnabled();
  });

  it("vuelve a deshabilitarse tras cambiar la contrasena con exito", async () => {
    // Issue #547, contrato 3: tras el exito el formulario se resetea y queda limpio
    vi.mocked(changePassword).mockResolvedValue({} as never);
    const actual = crypto.randomUUID();
    const nueva = crypto.randomUUID();
    renderProfile();

    fireEvent.change(await screen.findByLabelText("Contraseña actual"), { target: { value: actual } });
    fireEvent.change(screen.getByLabelText("Nueva contraseña"), { target: { value: nueva } });
    fireEvent.change(screen.getByLabelText("Confirmar nueva contraseña"), { target: { value: nueva } });
    fireEvent.click(screen.getByRole("button", { name: "Actualizar contraseña" }));

    await waitFor(() =>
      expect(toastMock).toHaveBeenCalledWith({ title: "Contraseña actualizada correctamente" }),
    );
    expect(screen.getByRole("button", { name: "Actualizar contraseña" })).toBeDisabled();
  });
});
