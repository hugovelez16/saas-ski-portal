import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AxiosError, AxiosHeaders, InternalAxiosRequestConfig } from "axios";
import AdminModulesPage from "@/app/(app)/admin/modules/page";
import { Toaster } from "@/components/ui/toaster";
import { toast } from "@/hooks/use-toast";
import api, { setErrorNotifier } from "@/lib/api";

vi.mock("@/hooks/use-mobile-layout", () => ({
  useMobileLayout: () => false,
}));

const originalAdapter = api.defaults.adapter;

afterEach(() => {
  api.defaults.adapter = originalAdapter;
  setErrorNotifier(null);
});

// Las cargas responden vacio; cualquier escritura falla con el status dado
function failWritesWith(status: number, detail: string) {
  api.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
    const response = { statusText: "", headers: {}, config: { ...config, headers: new AxiosHeaders() } };
    if (config.method === "get") return { ...response, status: 200, data: [] };
    throw new AxiosError(`status ${status}`, "ERR_BAD_RESPONSE", config, null, {
      ...response,
      status,
      data: { detail },
    });
  };
}

function submitNewModule() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <AdminModulesPage />
      <Toaster />
    </QueryClientProvider>
  );
  fireEvent.click(screen.getByRole("button", { name: "Nuevo Módulo" }));
  fireEvent.change(screen.getByPlaceholderText("export_pdf"), { target: { value: "modulo" } });
  fireEvent.change(screen.getByPlaceholderText("Exportación a PDF"), { target: { value: "Modulo" } });
  fireEvent.click(screen.getByRole("button", { name: "Crear Módulo" }));
}

// Issue #744: con un solo aviso visible, el local no puede sustituir al del interceptor
describe("Aviso de error en modulos", () => {
  it("conserva el aviso global cuando el interceptor ya notifico", async () => {
    setErrorNotifier((notification) => {
      toast({ variant: notification.variant, title: notification.title, description: notification.description });
    });
    failWritesWith(500, "Fallo interno");

    submitNewModule();

    expect(await screen.findByText("Error del servidor", { selector: "li *" })).toBeInTheDocument();
    // Deja que corra el onError de la mutacion
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(screen.getByText("Error del servidor", { selector: "li *" })).toBeInTheDocument();
    expect(screen.getByText("Fallo interno", { selector: "li *" })).toBeInTheDocument();
  });

  it("muestra el aviso local cuando el interceptor no notifica ese status", async () => {
    setErrorNotifier((notification) => {
      toast({ title: notification.title });
    });
    failWritesWith(400, "Codigo duplicado");

    submitNewModule();

    expect(await screen.findByText("Codigo duplicado", { selector: "li *" })).toBeInTheDocument();
  });
});
