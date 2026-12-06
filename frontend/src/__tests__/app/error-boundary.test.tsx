import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

const { createSupportReportMock } = vi.hoisted(() => ({
  createSupportReportMock: vi.fn(),
}));

vi.mock("@/lib/api/v2/support", () => ({
  createSupportReport: createSupportReportMock,
}));

import AppError from "@/app/(app)/error";
import { SupportReportProvider } from "@/components/support/support-report-context";

const renderPage = (error: Error, reset = vi.fn()) =>
  render(
    <SupportReportProvider>
      <AppError error={error} reset={reset} />
    </SupportReportProvider>,
  );

describe("AppError (app/(app)/error.tsx)", () => {
  beforeEach(() => {
    createSupportReportMock.mockReset();
  });

  it("muestra el aviso generico y el boton Reintentar, que llama a reset", () => {
    const reset = vi.fn();
    renderPage(new Error(crypto.randomUUID()), reset);

    expect(screen.getByText("Ha ocurrido un error inesperado")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));

    expect(reset).toHaveBeenCalledTimes(1);
  });

  // #94:Enviar a soporte desde la pagina de error envia solo el mensaje.
  it("Enviar a soporte envia type error con technical_detail solo con message, sin status", async () => {
    createSupportReportMock.mockResolvedValue({ id: "r-err" });
    const message = crypto.randomUUID();
    renderPage(new Error(message));

    fireEvent.click(screen.getByRole("button", { name: "Enviar a soporte" }));

    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Enviar a soporte" }));

    await waitFor(() => expect(createSupportReportMock).toHaveBeenCalledTimes(1));
    const body = createSupportReportMock.mock.calls[0][0] as Record<string, unknown>;
    expect(body).toMatchObject({
      type: "error",
      subject: "Error de la aplicacion",
    });
    const technical = body.technical_detail as Record<string, unknown>;
    expect(technical.message).toBe(message);
    expect(Object.keys(technical)).not.toContain("status");
    expect(Object.keys(technical)).not.toContain("endpoint");
    expect(Object.keys(technical)).toEqual(["message"]);
  });
});
