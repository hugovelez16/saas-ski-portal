import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const {
  authState,
  switchScope,
  apiGet,
  getMyCompanies,
  getCompany,
  createOwnCompany,
  renameCompany,
} = vi.hoisted(() => ({
  authState: { user: null as any },
  switchScope: vi.fn(),
  apiGet: vi.fn(),
  getMyCompanies: vi.fn(),
  getCompany: vi.fn(),
  createOwnCompany: vi.fn(),
  renameCompany: vi.fn(),
}));

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ user: authState.user, switchScope }),
}));

vi.mock("@/lib/api", () => ({
  default: { get: apiGet },
  setSessionExpiredHandler: vi.fn(),
  SUSPENDED_COMPANY_MESSAGE: "Tu empresa esta suspendida. Contacta con el administrador",
}));

// getCompanies (PA) se ejecuta real: GET /v2/companies sobre el apiGet mockeado.
vi.mock("@/lib/api/companies", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/companies")>();
  return { ...actual, getMyCompanies, getCompany, createOwnCompany, renameCompany };
});

import { ScopeSelectionDialog } from "@/components/auth/scope-selection-dialog";

const renderDialog = (onOpenChange: (open: boolean) => void = vi.fn()) => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <ScopeSelectionDialog open onOpenChange={onOpenChange} />
    </QueryClientProvider>
  );
};

// Vacia la cola de microtareas y timers pendientes dentro de act (resoluciones y rechazos de mocks).
const flush = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));

const workerUser = (over: Record<string, unknown> = {}) => ({
  id: "u-worker",
  email: "w@b.c",
  role: "user",
  isManager: false,
  isPlatformAdmin: false,
  isActive: true,
  activeCompanyId: "c1",
  activeRole: "worker",
  createdAt: "2026-01-01T00:00:00",
  ...over,
});

const adminUser = () => ({
  id: "admin1",
  email: "admin@b.c",
  role: "admin",
  isPlatformAdmin: true,
  isActive: true,
  activeCompanyId: null,
  activeRole: null,
  createdAt: "2026-01-01T00:00:00",
});

// Empresa autonoma unica del usuario: permite renombrar (#495).
const autonomaUnica = (over: Record<string, unknown> = {}) => ({
  id: "c1",
  name: "Autonoma SL",
  isManaged: false,
  hasSingleActiveMember: true,
  role: "worker",
  ...over,
});

describe("ScopeSelectionDialog - trabajos propios (#495)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authState.user = workerUser();
    getMyCompanies.mockResolvedValue([{ id: "c1", name: "Autonoma SL", role: "worker" }]);
    getCompany.mockResolvedValue(autonomaUnica());
    createOwnCompany.mockResolvedValue({ id: "c-new", name: "Clases de Ana", role: "worker" });
    renameCompany.mockResolvedValue({ id: "c1", name: "Clases con Ana" });
    apiGet.mockResolvedValue({ data: { items: [], total: 0 } });
  });

  // Issue #642: textos visibles del selector tras renombrar "Cambiar contexto" a "Cambiar de empresa".
  describe("textos del selector de empresas (#642)", () => {
    it("el titulo del dialogo es Tus empresas", async () => {
      renderDialog();

      expect(await screen.findByRole("dialog", { name: "Tus empresas" })).toBeTruthy();
    });

    it("la descripcion de un usuario no admin invita a elegir la empresa", async () => {
      renderDialog();

      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());
      expect(screen.getByText("Elige la empresa con la que quieres operar.")).toBeTruthy();
    });

    it("la descripcion del admin explica gestionar, ver en solo lectura o volver a administrador", async () => {
      authState.user = adminUser();

      renderDialog();

      await waitFor(() => expect(apiGet).toHaveBeenCalled());
      await flush();
      expect(
        screen.getByText(
          "Como Administrador, puedes elegir cualquier empresa para gestionarla, verla en modo solo lectura como gestor o trabajador, o volver a la vista de administrador."
        )
      ).toBeTruthy();
    });

    it("el boton de crear se llama Nueva empresa y su campo tiene el placeholder Nombre de la empresa", async () => {
      renderDialog();

      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());
      fireEvent.click(screen.getByRole("button", { name: "Nueva empresa" }));

      expect(screen.getByPlaceholderText("Nombre de la empresa")).toBeTruthy();
    });

    it("bajo el boton de crear aparece la nota de empresa autonoma a un usuario no admin", async () => {
      renderDialog();

      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());
      expect(screen.getByText("Una empresa creada por ti es solo tuya (empresa autónoma).")).toBeTruthy();
    });

    it("la nota de empresa autonoma no aparece en vista de solo lectura", async () => {
      authState.user = workerUser({ isReadOnlyView: true });

      renderDialog();

      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());
      expect(screen.queryByText("Una empresa creada por ti es solo tuya (empresa autónoma).")).toBeNull();
    });

    it("la nota de empresa autonoma no aparece al admin", async () => {
      authState.user = adminUser();

      renderDialog();

      await waitFor(() => expect(apiGet).toHaveBeenCalled());
      await flush();
      expect(screen.queryByText("Una empresa creada por ti es solo tuya (empresa autónoma).")).toBeNull();
    });
  });

  describe("crear trabajo propio", () => {
    // R-EMP-06: cualquier usuario no PA puede crear su propio trabajo
    it("muestra Nueva empresa a un usuario no PA", async () => {
      renderDialog();

      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());
      expect(screen.getByRole("button", { name: "Nueva empresa" })).toBeTruthy();
    });

    it("muestra Nueva empresa aunque la lista de empresas este vacia", async () => {
      getMyCompanies.mockResolvedValue([]);
      authState.user = workerUser({ activeCompanyId: null, activeRole: null });

      renderDialog();

      await waitFor(() => expect(screen.getByText("No hay empresas disponibles.")).toBeTruthy());
      expect(screen.getByRole("button", { name: "Nueva empresa" })).toBeTruthy();
    });

    // R-EMP-06: el PA no crea trabajos propios desde este selector
    it("no muestra Nueva empresa al PA", async () => {
      authState.user = adminUser();

      renderDialog();

      await waitFor(() => expect(apiGet).toHaveBeenCalled());
      await flush();
      expect(screen.queryByRole("button", { name: "Nueva empresa" })).toBeNull();
    });

    it("no muestra Nueva empresa en vista de solo lectura", async () => {
      authState.user = workerUser({ isReadOnlyView: true });

      renderDialog();

      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());
      expect(screen.queryByRole("button", { name: "Nueva empresa" })).toBeNull();
    });

    it("al pulsar Nueva empresa muestra el formulario con etiqueta, maxLength 120 y botones", async () => {
      renderDialog();
      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());

      fireEvent.click(screen.getByRole("button", { name: "Nueva empresa" }));

      const input = screen.getByLabelText("Nombre de la empresa");
      expect(input).toHaveAttribute("maxLength", "120");
      expect(screen.getByRole("button", { name: "Crear" })).toBeTruthy();
      expect(screen.getByRole("button", { name: "Cancelar" })).toBeTruthy();
    });

    it("Crear esta deshabilitado con nombre vacio o solo espacios", async () => {
      renderDialog();
      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());
      fireEvent.click(screen.getByRole("button", { name: "Nueva empresa" }));

      const crear = screen.getByRole("button", { name: "Crear" });
      expect(crear).toBeDisabled();

      fireEvent.change(screen.getByLabelText("Nombre de la empresa"), { target: { value: "   " } });
      expect(screen.getByRole("button", { name: "Crear" })).toBeDisabled();

      fireEvent.change(screen.getByLabelText("Nombre de la empresa"), { target: { value: "Clases" } });
      expect(screen.getByRole("button", { name: "Crear" })).not.toBeDisabled();
    });

    it("Cancelar cierra el formulario sin llamar a la API", async () => {
      const onOpenChange = vi.fn();
      renderDialog(onOpenChange);
      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());
      fireEvent.click(screen.getByRole("button", { name: "Nueva empresa" }));
      fireEvent.change(screen.getByLabelText("Nombre de la empresa"), { target: { value: "Clases de Ana" } });

      fireEvent.click(screen.getByRole("button", { name: "Cancelar" }));

      expect(screen.queryByLabelText("Nombre de la empresa")).toBeNull();
      expect(createOwnCompany).not.toHaveBeenCalled();
      expect(switchScope).not.toHaveBeenCalled();
      expect(onOpenChange).not.toHaveBeenCalled();
    });

    // R-EMP-06: el nombre se envia recortado; despues se cambia a la empresa creada y se cierra el dialogo
    it("Crear llama a createOwnCompany con el nombre recortado, switchScope con el id y cierra el dialogo", async () => {
      const onOpenChange = vi.fn();
      renderDialog(onOpenChange);
      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());
      fireEvent.click(screen.getByRole("button", { name: "Nueva empresa" }));
      fireEvent.change(screen.getByLabelText("Nombre de la empresa"), { target: { value: "  Clases de Ana  " } });

      fireEvent.click(screen.getByRole("button", { name: "Crear" }));

      await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
      expect(createOwnCompany).toHaveBeenCalledTimes(1);
      expect(createOwnCompany.mock.calls[0][0]).toBe("Clases de Ana");
      expect(switchScope).toHaveBeenCalledTimes(1);
      expect(switchScope.mock.calls[0][0]).toBe("c-new");
      expect(createOwnCompany.mock.invocationCallOrder[0]).toBeLessThan(switchScope.mock.invocationCallOrder[0]);
      expect(switchScope.mock.invocationCallOrder[0]).toBeLessThan(onOpenChange.mock.invocationCallOrder[0]);
    });

    it("con la peticion pendiente Crear queda deshabilitado y un segundo envio no vuelve a llamar", async () => {
      createOwnCompany.mockReturnValue(new Promise(() => {}));
      renderDialog();
      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());
      fireEvent.click(screen.getByRole("button", { name: "Nueva empresa" }));
      fireEvent.change(screen.getByLabelText("Nombre de la empresa"), { target: { value: "Clases de Ana" } });

      fireEvent.click(screen.getByRole("button", { name: "Crear" }));
      await waitFor(() => expect(createOwnCompany).toHaveBeenCalledTimes(1));

      expect(screen.getByRole("button", { name: "Crear" })).toBeDisabled();
      fireEvent.click(screen.getByRole("button", { name: "Crear" }));
      await flush();

      expect(createOwnCompany).toHaveBeenCalledTimes(1);
    });

    // R-EMP-06: con 409 (maximo de trabajos propios, R-EMP-52) no se cambia de contexto y el formulario se puede reintentar
    it("si createOwnCompany rechaza no cambia de contexto, conserva el texto y permite reintentar", async () => {
      const onOpenChange = vi.fn();
      const conflicto = Object.assign(new Error("Conflict"), { response: { status: 409 } });
      createOwnCompany.mockRejectedValueOnce(conflicto);
      renderDialog(onOpenChange);
      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());
      fireEvent.click(screen.getByRole("button", { name: "Nueva empresa" }));
      fireEvent.change(screen.getByLabelText("Nombre de la empresa"), { target: { value: "Clases de Ana" } });

      fireEvent.click(screen.getByRole("button", { name: "Crear" }));
      await waitFor(() => expect(createOwnCompany).toHaveBeenCalledTimes(1));
      await flush();

      expect(switchScope).not.toHaveBeenCalled();
      expect(onOpenChange).not.toHaveBeenCalled();
      expect(screen.getByLabelText("Nombre de la empresa")).toHaveValue("Clases de Ana");
      expect(screen.getByRole("button", { name: "Crear" })).not.toBeDisabled();

      // Reintento: la segunda llamada tiene exito
      createOwnCompany.mockResolvedValueOnce({ id: "c-new", name: "Clases de Ana", role: "worker" });
      fireEvent.click(screen.getByRole("button", { name: "Crear" }));

      await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
      expect(createOwnCompany).toHaveBeenCalledTimes(2);
      expect(createOwnCompany.mock.calls[1][0]).toBe("Clases de Ana");
      expect(switchScope.mock.calls[0][0]).toBe("c-new");
    });
  });

  describe("cambiar nombre de la empresa activa", () => {
    // R-EMP-07: worker unico miembro de empresa autonoma puede renombrar la empresa activa
    it("muestra Cambiar nombre en la tarjeta de la empresa activa con permiso", async () => {
      renderDialog();

      await waitFor(() => expect(screen.getByRole("button", { name: "Cambiar nombre" })).toBeTruthy());

      expect(screen.getByRole("button", { name: "Cambiar nombre" })).toBeTruthy();
    });

    // R-EMP-07: en empresa gestionada el worker no renombra
    it("no muestra Cambiar nombre si la empresa esta gestionada", async () => {
      getCompany.mockResolvedValue(autonomaUnica({ isManaged: true }));
      renderDialog();

      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());
      await flush();

      expect(screen.queryByRole("button", { name: "Cambiar nombre" })).toBeNull();
    });

    // #466/#495: con mas de un miembro activo no se renombra
    it("no muestra Cambiar nombre si hay mas de un miembro activo", async () => {
      getCompany.mockResolvedValue(autonomaUnica({ hasSingleActiveMember: false }));
      renderDialog();

      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());
      await flush();

      expect(screen.queryByRole("button", { name: "Cambiar nombre" })).toBeNull();
    });

    // Solo en la tarjeta de la empresa activa: la otra empresa muestra Entrar y no Cambiar nombre
    it("no muestra Cambiar nombre en empresas no activas", async () => {
      getMyCompanies.mockResolvedValue([
        { id: "c1", name: "Autonoma SL", role: "worker" },
        { id: "c2", name: "Otra SL", role: "worker" },
      ]);
      renderDialog();

      await waitFor(() => expect(screen.getByText("Otra SL")).toBeTruthy());
      await flush();

      expect(screen.getAllByRole("button", { name: "Cambiar nombre" })).toHaveLength(1);
      expect(screen.getByRole("button", { name: "Entrar" })).toBeTruthy();
    });

    // El PA no usa este flujo: renombrar lo hace desde administracion
    it("no muestra Cambiar nombre al PA", async () => {
      authState.user = adminUser();
      apiGet.mockResolvedValue({ data: { items: [{ id: "c1", name: "Autonoma SL", is_active: true }], total: 1 } });
      getCompany.mockResolvedValue(autonomaUnica());
      renderDialog();

      await waitFor(() => expect(screen.getByText("Autonoma SL")).toBeTruthy());
      await flush();

      expect(screen.queryByRole("button", { name: "Cambiar nombre" })).toBeNull();
    });

    it("al pulsar Cambiar nombre precarga el nombre actual y muestra Guardar y Cancelar", async () => {
      renderDialog();
      await waitFor(() => expect(screen.getByRole("button", { name: "Cambiar nombre" })).toBeTruthy());

      fireEvent.click(screen.getByRole("button", { name: "Cambiar nombre" }));

      expect(screen.getByLabelText("Nombre de la empresa")).toHaveValue("Autonoma SL");
      expect(screen.getByRole("button", { name: "Guardar" })).toBeTruthy();
      expect(screen.getByRole("button", { name: "Cancelar" })).toBeTruthy();
    });

    it("Guardar esta deshabilitado con nombre vacio, solo espacios o sin cambios", async () => {
      renderDialog();
      await waitFor(() => expect(screen.getByRole("button", { name: "Cambiar nombre" })).toBeTruthy());
      fireEvent.click(screen.getByRole("button", { name: "Cambiar nombre" }));

      // Sin cambios
      expect(screen.getByRole("button", { name: "Guardar" })).toBeDisabled();

      fireEvent.change(screen.getByLabelText("Nombre de la empresa"), { target: { value: "" } });
      expect(screen.getByRole("button", { name: "Guardar" })).toBeDisabled();

      fireEvent.change(screen.getByLabelText("Nombre de la empresa"), { target: { value: "   " } });
      expect(screen.getByRole("button", { name: "Guardar" })).toBeDisabled();

      fireEvent.change(screen.getByLabelText("Nombre de la empresa"), { target: { value: "Clases con Ana" } });
      expect(screen.getByRole("button", { name: "Guardar" })).not.toBeDisabled();
    });

    it("Cancelar cierra el formulario de renombrado sin llamar a la API", async () => {
      const onOpenChange = vi.fn();
      renderDialog(onOpenChange);
      await waitFor(() => expect(screen.getByRole("button", { name: "Cambiar nombre" })).toBeTruthy());
      fireEvent.click(screen.getByRole("button", { name: "Cambiar nombre" }));
      fireEvent.change(screen.getByLabelText("Nombre de la empresa"), { target: { value: "Otro" } });

      fireEvent.click(screen.getByRole("button", { name: "Cancelar" }));

      expect(screen.queryByRole("button", { name: "Guardar" })).toBeNull();
      expect(renameCompany).not.toHaveBeenCalled();
      expect(switchScope).not.toHaveBeenCalled();
      expect(onOpenChange).not.toHaveBeenCalled();
    });

    // #495: Guardar renombra con el nombre recortado, no cambia de contexto, recarga la lista y cierra el formulario
    it("Guardar llama a renameCompany con el nombre recortado, recarga empresas y cierra el formulario sin cerrar el dialogo", async () => {
      const onOpenChange = vi.fn();
      renderDialog(onOpenChange);
      await waitFor(() => expect(screen.getByRole("button", { name: "Cambiar nombre" })).toBeTruthy());
      fireEvent.click(screen.getByRole("button", { name: "Cambiar nombre" }));
      fireEvent.change(screen.getByLabelText("Nombre de la empresa"), { target: { value: "  Clases con Ana  " } });
      const llamadasAntes = getMyCompanies.mock.calls.length;

      fireEvent.click(screen.getByRole("button", { name: "Guardar" }));

      await waitFor(() => expect(screen.queryByRole("button", { name: "Guardar" })).toBeNull());
      expect(renameCompany).toHaveBeenCalledTimes(1);
      expect(renameCompany.mock.calls[0][0]).toBe("c1");
      expect(renameCompany.mock.calls[0][1]).toBe("Clases con Ana");
      expect(getMyCompanies.mock.calls.length).toBeGreaterThan(llamadasAntes);
      expect(switchScope).not.toHaveBeenCalled();
      expect(onOpenChange).not.toHaveBeenCalled();
    });
  });
});
