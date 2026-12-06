import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { SupportErrorDetail } from "@/lib/api";

const { createSupportReportMock } = vi.hoisted(() => ({
  createSupportReportMock: vi.fn(),
}));

vi.mock("@/lib/api/v2/support", () => ({
  createSupportReport: createSupportReportMock,
}));

import { SupportReportDialog } from "@/components/support/support-report-dialog";
import {
  SupportReportProvider,
  useSupportReport,
} from "@/components/support/support-report-context";

const TECHNICAL_KEYS = ["endpoint", "message", "method", "request_id", "status"];

const sentBody = (index = 0): Record<string, unknown> =>
  createSupportReportMock.mock.calls[index][0] as Record<string, unknown>;

const renderManual = (onOpenChange = vi.fn()) =>
  render(<SupportReportDialog open onOpenChange={onOpenChange} />);

const renderError = (detail: SupportErrorDetail, errorTitle = "Error del servidor") =>
  render(
    <SupportReportDialog open onOpenChange={vi.fn()} errorDetail={detail} errorTitle={errorTitle} />,
  );

describe("SupportReportDialog (modo manual)", () => {
  beforeEach(() => {
    createSupportReportMock.mockReset();
  });

  // #94:modo manual con asunto y descripcion obligatorios.
  it("muestra error de validacion en asunto y descripcion vacios y no envia", () => {
    renderManual();

    fireEvent.click(screen.getByRole("button", { name: "Enviar" }));

    expect(screen.getByText("El asunto es obligatorio")).toBeTruthy();
    expect(screen.getByText("La descripcion es obligatoria")).toBeTruthy();
    expect(createSupportReportMock).not.toHaveBeenCalled();
  });

  it("muestra los campos Asunto y Descripcion", () => {
    renderManual();

    expect(screen.getByLabelText("Asunto")).toBeTruthy();
    expect(screen.getByLabelText("Descripcion")).toBeTruthy();
  });

  // #94: envia type manual con url sin query ni hash y sin technical_detail.
  it("envia type manual con la url sin query ni hash y sin technical_detail", async () => {
    window.history.pushState({}, "", "/soporte/pagina?tab=1#seccion");
    createSupportReportMock.mockResolvedValue({ id: "r-1" });
    renderManual();

    fireEvent.change(screen.getByLabelText("Asunto"), { target: { value: "No carga el calendario" } });
    fireEvent.change(screen.getByLabelText("Descripcion"), { target: { value: "Pasa al entrar en la vista" } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }));

    await waitFor(() => expect(createSupportReportMock).toHaveBeenCalledTimes(1));
    const body = sentBody();
    expect(body).toMatchObject({
      type: "manual",
      subject: "No carga el calendario",
      description: "Pasa al entrar en la vista",
      url: `${window.location.origin}/soporte/pagina`,
    });
    expect(body.url).not.toContain("?");
    expect(body.url).not.toContain("#");
    expect(body.technical_detail).toBeUndefined();
    window.history.pushState({}, "", "/");
  });

  // #94: resultado del envio.
  it("muestra 'Reporte enviado' con 201", async () => {
    createSupportReportMock.mockResolvedValue({ id: "r-2" });
    renderManual();

    fireEvent.change(screen.getByLabelText("Asunto"), { target: { value: "Asunto" } });
    fireEvent.change(screen.getByLabelText("Descripcion"), { target: { value: "Descripcion" } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }));

    expect(await screen.findByText("Reporte enviado")).toBeTruthy();
  });

  it("muestra el aviso de limite por hora con 429", async () => {
    createSupportReportMock.mockRejectedValue({ response: { status: 429 } });
    renderManual();

    fireEvent.change(screen.getByLabelText("Asunto"), { target: { value: "Asunto" } });
    fireEvent.change(screen.getByLabelText("Descripcion"), { target: { value: "Descripcion" } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }));

    expect(
      await screen.findByText("Has alcanzado el limite de reportes por hora. Intentalo mas tarde."),
    ).toBeTruthy();
  });

  it("muestra el error generico ante otro fallo del envio", async () => {
    createSupportReportMock.mockRejectedValue({ response: { status: 500 } });
    renderManual();

    fireEvent.change(screen.getByLabelText("Asunto"), { target: { value: "Asunto" } });
    fireEvent.change(screen.getByLabelText("Descripcion"), { target: { value: "Descripcion" } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }));

    expect(
      await screen.findByText("No se ha podido enviar el reporte. Intentalo de nuevo."),
    ).toBeTruthy();
  });
});

describe("SupportReportDialog (modo error)", () => {
  const fullDetail = {
    endpoint: "/v2/companies",
    method: "GET",
    status: 500,
    message: "boom",
    request_id: "req-1",
    extra: "no debe viajar",
  } as SupportErrorDetail;

  beforeEach(() => {
    createSupportReportMock.mockReset();
  });

  // #94: modo error solo muestra el comentario opcional.
  it("muestra un unico campo Comentario (opcional) y el boton Enviar a soporte", () => {
    renderError(fullDetail);

    expect(screen.getByLabelText("Comentario (opcional)")).toBeTruthy();
    expect(screen.queryByLabelText("Asunto")).toBeNull();
    expect(screen.queryByLabelText("Descripcion")).toBeNull();
    expect(screen.getByRole("button", { name: "Enviar a soporte" })).toBeTruthy();
  });

  // #94: technical_detail solo con las 5 claves; description omitida si el comentario esta vacio.
  it("envia type error con las 5 claves de technical_detail y sin description si no hay comentario", async () => {
    createSupportReportMock.mockResolvedValue({ id: "r-3" });
    renderError(fullDetail, "Error del servidor");

    fireEvent.click(screen.getByRole("button", { name: "Enviar a soporte" }));

    await waitFor(() => expect(createSupportReportMock).toHaveBeenCalledTimes(1));
    const body = sentBody();
    expect(body).toMatchObject({
      type: "error",
      subject: "Error del servidor",
      url: `${window.location.origin}${window.location.pathname}`,
      technical_detail: {
        endpoint: "/v2/companies",
        method: "GET",
        status: 500,
        message: "boom",
        request_id: "req-1",
      },
    });
    expect(body.description).toBeUndefined();
    const technical = body.technical_detail as Record<string, unknown>;
    expect(Object.keys(technical).sort()).toEqual(TECHNICAL_KEYS);
    expect(technical).not.toHaveProperty("extra");
  });

  it("envia el comentario como description cuando se rellena", async () => {
    createSupportReportMock.mockResolvedValue({ id: "r-4" });
    renderError(fullDetail);

    fireEvent.change(screen.getByLabelText("Comentario (opcional)"), {
      target: { value: "Pasa al cargar reservas" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Enviar a soporte" }));

    await waitFor(() => expect(createSupportReportMock).toHaveBeenCalledTimes(1));
    expect(sentBody()).toMatchObject({
      type: "error",
      description: "Pasa al cargar reservas",
    });
  });

  // #94: las claves undefined no se envian (sin status ni request_id en un fallo de red).
  it("omite las claves undefined de technical_detail", async () => {
    createSupportReportMock.mockResolvedValue({ id: "r-5" });
    renderError({ endpoint: "/x", method: "GET", message: "Network Error" }, "Error de conexion");

    fireEvent.click(screen.getByRole("button", { name: "Enviar a soporte" }));

    await waitFor(() => expect(createSupportReportMock).toHaveBeenCalledTimes(1));
    const technical = sentBody().technical_detail as Record<string, unknown>;
    expect(Object.keys(technical).sort()).toEqual(["endpoint", "message", "method"]);
    expect(technical).not.toHaveProperty("status");
    expect(technical).not.toHaveProperty("request_id");
  });

  // #94: el aviso de limite tambien aplica en modo error.
  it("muestra el aviso de limite por hora con 429 en modo error", async () => {
    createSupportReportMock.mockRejectedValue({ response: { status: 429 } });
    renderError(fullDetail);

    fireEvent.click(screen.getByRole("button", { name: "Enviar a soporte" }));

    expect(
      await screen.findByText("Has alcanzado el limite de reportes por hora. Intentalo mas tarde."),
    ).toBeTruthy();
  });
});

describe("SupportReportProvider y useSupportReport", () => {
  beforeEach(() => {
    createSupportReportMock.mockReset();
  });

  function Consumer({ detail, title }: { detail?: SupportErrorDetail; title?: string }) {
    const { openSupportReport } = useSupportReport();
    return (
      <button onClick={() => openSupportReport(detail, title)}>Abrir soporte</button>
    );
  }

  // #94: fuera del provider el hook es un no-op.
  it("fuera del provider openSupportReport no hace nada y no lanza", () => {
    render(<Consumer />);

    expect(() => fireEvent.click(screen.getByRole("button", { name: "Abrir soporte" }))).not.toThrow();
    expect(screen.queryByLabelText("Asunto")).toBeNull();
    expect(screen.queryByLabelText("Comentario (opcional)")).toBeNull();
  });

  it("el provider renderiza sus hijos", () => {
    render(
      <SupportReportProvider>
        <p>Contenido de la app</p>
      </SupportReportProvider>,
    );

    expect(screen.getByText("Contenido de la app")).toBeTruthy();
  });

  // #94: openSupportReport() sin argumentos abre el modo manual.
  it("openSupportReport sin argumentos abre el dialogo en modo manual", async () => {
    render(
      <SupportReportProvider>
        <Consumer />
      </SupportReportProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Abrir soporte" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText("Asunto")).toBeTruthy();
    expect(within(dialog).getByLabelText("Descripcion")).toBeTruthy();
    expect(within(dialog).queryByLabelText("Comentario (opcional)")).toBeNull();
  });

  // #94: openSupportReport(detail, title) abre el modo error.
  it("openSupportReport con detalle abre el dialogo en modo error", async () => {
    render(
      <SupportReportProvider>
        <Consumer
          detail={{ endpoint: "/x", method: "GET", status: 502, message: "Bad gateway" }}
          title="Error del servidor"
        />
      </SupportReportProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Abrir soporte" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText("Comentario (opcional)")).toBeTruthy();
    expect(within(dialog).queryByLabelText("Asunto")).toBeNull();
  });
});
