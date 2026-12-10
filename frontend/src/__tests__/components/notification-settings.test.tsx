import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Issue #97: configuracion de notificaciones de turnos por empresa.
// El modulo de API se mockea; el componente debe mostrar los datos, guardar y mostrar el 422 del servidor.

const { toast } = vi.hoisted(() => ({ toast: vi.fn() }));

// jsdom no implementa ResizeObserver, que usan los componentes Radix (RadioGroup, Checkbox).
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

vi.mock("@/hooks/use-toast", () => ({
  useToast: () => ({ toast }),
}));

vi.mock("@/lib/api/v2/notification-settings", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/v2/notification-settings")>();
  return {
    ...actual,
    getNotificationSettings: vi.fn(),
    saveNotificationSettings: vi.fn(),
  };
});

import { NotificationSettings } from "@/components/push/notification-settings";
import {
  getNotificationSettings,
  saveNotificationSettings,
  type NotificationSettings as NotificationSettingsData,
} from "@/lib/api/v2/notification-settings";

const COMPANY_ID = "empresa-1";

function datosIniciales(): NotificationSettingsData {
  return {
    mode: "automatico",
    email_fallback: false,
    updated_at: "2026-12-01T10:00:00Z",
    templates: {
      work_log_assigned: { title: "Nuevo turno", body: "Tienes un turno en {empresa}." },
      work_log_changed: { title: "Turno modificado", body: "Revisa el turno de {tipo}." },
      work_log_cancelled: { title: "Turno cancelado", body: "El turno del {fecha_inicio} se ha cancelado." },
    },
  };
}

function renderComponent() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <NotificationSettings companyId={COMPANY_ID} />
    </QueryClientProvider>,
  );
}

function errorValidacion(mensaje: string) {
  return {
    response: {
      status: 422,
      data: {
        detail: [{ loc: ["body", "templates", "work_log_assigned", "body"], msg: mensaje }],
      },
    },
  };
}

describe("NotificationSettings", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renderiza la configuracion cargada y la lista de variables", async () => {
    vi.mocked(getNotificationSettings).mockResolvedValue(datosIniciales());

    renderComponent();

    expect(await screen.findByRole("radio", { name: "Automático" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "Manual" })).not.toBeChecked();
    expect(screen.getByRole("checkbox")).not.toBeChecked();
    expect(screen.getByLabelText("Título", { selector: "#notif-work_log_assigned-titulo" })).toHaveValue("Nuevo turno");
    expect(screen.getByLabelText("Cuerpo", { selector: "#notif-work_log_changed-cuerpo" })).toHaveValue(
      "Revisa el turno de {tipo}.",
    );
    expect(screen.getByText(/Variables permitidas: \{empresa\}, \{tipo\}, \{fecha_inicio\}, \{fecha_fin\}/)).toBeInTheDocument();
    expect(screen.getByText(/No se admiten importes/)).toBeInTheDocument();
    expect(getNotificationSettings).toHaveBeenCalledWith(COMPANY_ID);
  });

  it("guarda los cambios con el cuerpo editado", async () => {
    vi.mocked(getNotificationSettings).mockResolvedValue(datosIniciales());
    vi.mocked(saveNotificationSettings).mockImplementation(async (_companyId, body) => ({
      ...body,
      updated_at: "2026-12-08T10:00:00Z",
    }));

    renderComponent();
    await screen.findByRole("radio", { name: "Automático" });

    fireEvent.click(screen.getByRole("radio", { name: "Manual" }));
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.change(screen.getByLabelText("Título", { selector: "#notif-work_log_cancelled-titulo" }), {
      target: { value: "Turno anulado" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar notificaciones" }));

    await waitFor(() => expect(saveNotificationSettings).toHaveBeenCalledTimes(1));
    expect(saveNotificationSettings).toHaveBeenCalledWith(COMPANY_ID, {
      mode: "manual",
      email_fallback: true,
      templates: {
        ...datosIniciales().templates,
        work_log_cancelled: {
          title: "Turno anulado",
          body: "El turno del {fecha_inicio} se ha cancelado.",
        },
      },
    });
    await waitFor(() =>
      expect(toast).toHaveBeenCalledWith({ title: "Configuración de notificaciones guardada" }),
    );
  });

  it("muestra el error 422 del servidor sin guardar", async () => {
    vi.mocked(getNotificationSettings).mockResolvedValue(datosIniciales());
    vi.mocked(saveNotificationSettings).mockRejectedValue(
      errorValidacion("La variable {importe} no está permitida"),
    );

    renderComponent();
    await screen.findByRole("radio", { name: "Automático" });

    fireEvent.click(screen.getByRole("button", { name: "Guardar notificaciones" }));

    expect(
      await screen.findByText(/La variable \{importe\} no está permitida/),
    ).toBeInTheDocument();
    expect(toast).not.toHaveBeenCalled();
  });
});
