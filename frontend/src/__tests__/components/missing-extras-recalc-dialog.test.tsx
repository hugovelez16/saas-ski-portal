import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor, cleanup } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MissingExtrasRecalcDialog } from "@/components/rates/missing-extras-recalc-dialog";

// Issue #564: diálogo de recalculo de turnos con pluses marcados sin importe.

const apiMocks = vi.hoisted(() => ({
    preview: vi.fn(),
    apply: vi.fn(),
}));

const toastMock = vi.hoisted(() => ({
    toast: vi.fn(),
}));

vi.mock("@/lib/api/v2/missing-extras", () => ({
    previewMissingExtras: apiMocks.preview,
    applyMissingExtras: apiMocks.apply,
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: toastMock.toast }),
}));

const COMPANY_ID = "company-1";
const USER_ID = "user-1";
const TRIGGER = "Recalcular turnos con pluses pendientes";
const CONFIRM = "Confirmar y recalcular";
const PREVIEW = "Ver cambios";
const FROM_LABEL = "Desde";
const TO_LABEL = "Hasta";
const EMPTY_MESSAGE = "No hay turnos que recalcular en ese periodo";
const DETAIL = "El rango de fechas supera el limite";

const WORKLOG_DEFINITIONS = {
    tarde: {
        label: "Tarde",
        unit: "hours",
        options: [{ name: "Nocturnidad", per_unit: false }],
    },
    particular: {
        label: "Clase particular",
        unit: "hours",
        options: [{ name: "Coordinacion", per_unit: false }],
    },
};

// Dos turnos con importes distintos para que cada cifra sea identificable en el DOM.
const PREVIEW_RESULT = {
    items: [
        {
            workLogId: "wl-1",
            type: "tarde",
            startDate: "2026-01-10",
            endDate: "2026-01-10",
            extras: ["nocturnidad"],
            currentNetAmount: 36,
            currentGrossAmount: 40,
            newNetAmount: 50,
            newGrossAmount: 55,
        },
        {
            workLogId: "wl-2",
            type: "particular",
            startDate: "2026-01-20",
            endDate: "2026-01-20",
            extras: ["coordinacion"],
            currentNetAmount: 18,
            currentGrossAmount: 20,
            newNetAmount: 27,
            newGrossAmount: 30,
        },
    ],
    count: 2,
    pendingCount: 0,
    currentGrossTotal: 60,
    newGrossTotal: 85,
};

const EMPTY_RESULT = {
    items: [],
    count: 0,
    pendingCount: 0,
    currentGrossTotal: 0,
    newGrossTotal: 0,
};

function renderDialog() {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
    });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
    render(
        <QueryClientProvider client={queryClient}>
            <MissingExtrasRecalcDialog
                companyId={COMPANY_ID}
                userId={USER_ID}
                worklogDefinitions={WORKLOG_DEFINITIONS}
            />
        </QueryClientProvider>
    );
    return { invalidateSpy };
}

function openDialog() {
    fireEvent.click(screen.getByRole("button", { name: TRIGGER }));
}

function setPeriod(from: string, to: string) {
    fireEvent.change(screen.getByLabelText(FROM_LABEL), { target: { value: from } });
    fireEvent.change(screen.getByLabelText(TO_LABEL), { target: { value: to } });
}

// Abre el diálogo, fija el periodo y pide la vista previa.
async function loadPreview(result: unknown = PREVIEW_RESULT) {
    apiMocks.preview.mockResolvedValue(result);
    openDialog();
    setPeriod("2026-01-01", "2026-01-31");
    fireEvent.click(screen.getByRole("button", { name: PREVIEW }));
    await waitFor(() => expect(apiMocks.preview).toHaveBeenCalledTimes(1));
}

describe("MissingExtrasRecalcDialog", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        apiMocks.preview.mockReset();
        apiMocks.apply.mockReset();
    });

    afterEach(() => {
        cleanup();
        vi.useRealTimers();
    });

    // Contrato #564: boton disparador type="button" con el texto fijo
    it("renders the trigger button with type button and the fixed label", () => {
        renderDialog();

        const trigger = screen.getByRole("button", { name: TRIGGER });
        expect(trigger).toHaveAttribute("type", "button");
    });

    // Contrato #564: abrir el diálogo no pide vista previa ni aplica nada
    it("opens the dialog without calling the API", () => {
        renderDialog();

        openDialog();

        expect(screen.getByRole("dialog")).toBeInTheDocument();
        expect(apiMocks.preview).not.toHaveBeenCalled();
        expect(apiMocks.apply).not.toHaveBeenCalled();
    });

    // Contrato #564: por defecto, desde el primer dia del mes actual hasta hoy
    it("defaults the period to the first day of the current month and today", () => {
        vi.useFakeTimers({ toFake: ["Date"] });
        vi.setSystemTime(new Date(2026, 11, 15, 12, 0, 0));
        renderDialog();

        openDialog();

        expect(screen.getByLabelText(FROM_LABEL)).toHaveValue("2026-12-01");
        expect(screen.getByLabelText(TO_LABEL)).toHaveValue("2026-12-15");
    });

    // R-TUR-20, R-TUR-21 / Contrato #564: "Ver cambios" pide la vista previa con las fechas elegidas y no aplica
    it("requests the preview with the chosen dates and does not apply", async () => {
        renderDialog();

        await loadPreview();

        expect(apiMocks.preview).toHaveBeenCalledWith(COMPANY_ID, USER_ID, {
            startDate: "2026-01-01",
            endDate: "2026-01-31",
        });
        expect(apiMocks.apply).not.toHaveBeenCalled();
    });

    // R-TUR-21 / Contrato #564: la vista previa muestra la lista con etiqueta del tipo, fecha, pluses e importes
    // actual y nuevo, y los totales, antes de guardar
    it("shows type label, date, extras and current and new amounts with totals", async () => {
        renderDialog();

        await loadPreview();

        expect((await screen.findAllByText(/Tarde/)).length).toBeGreaterThanOrEqual(1);
        expect(screen.getAllByText(/Clase particular/).length).toBeGreaterThanOrEqual(1);
        expect(screen.getAllByText(/nocturnidad/i).length).toBeGreaterThanOrEqual(1);
        expect(screen.getAllByText(/36,00/).length).toBeGreaterThanOrEqual(1);
        expect(screen.getAllByText(/40,00/).length).toBeGreaterThanOrEqual(1);
        expect(screen.getAllByText(/50,00/).length).toBeGreaterThanOrEqual(1);
        expect(screen.getAllByText(/55,00/).length).toBeGreaterThanOrEqual(1);
        expect(screen.getAllByText(/60,00/).length).toBeGreaterThanOrEqual(1);
        expect(screen.getAllByText(/85,00/).length).toBeGreaterThanOrEqual(1);
    });

    // Contrato #564: el boton de confirmar no existe sin vista previa
    it("does not render the confirm button before a preview", () => {
        renderDialog();

        openDialog();

        expect(screen.queryByRole("button", { name: CONFIRM })).not.toBeInTheDocument();
    });

    // R-TUR-21 / Contrato #564: el boton de confirmar solo existe con una vista previa con count > 0
    it("renders the confirm button when the preview has count greater than 0", async () => {
        renderDialog();

        await loadPreview();

        expect(await screen.findByRole("button", { name: CONFIRM })).toBeInTheDocument();
    });

    // Contrato #564: con count 0 no hay confirmar y se explica el motivo
    it("shows the empty message and no confirm button when count is 0", async () => {
        renderDialog();

        await loadPreview(EMPTY_RESULT);

        expect(await screen.findByText(EMPTY_MESSAGE)).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: CONFIRM })).not.toBeInTheDocument();
    });

    // Contrato #564: pendingCount 1 en singular
    it("uses the singular message when pendingCount is 1", async () => {
        renderDialog();

        await loadPreview({ ...PREVIEW_RESULT, pendingCount: 1 });

        expect(await screen.findByText(/1 turno sigue con un plus sin importe en la tarifa/)).toBeInTheDocument();
        expect(screen.queryByText(/1 turnos siguen/)).not.toBeInTheDocument();
    });

    // Contrato #564: pendingCount mayor que 1 en plural
    it("uses the plural message when pendingCount is greater than 1", async () => {
        renderDialog();

        await loadPreview({ ...PREVIEW_RESULT, pendingCount: 2 });

        expect(await screen.findByText(/2 turnos siguen con un plus sin importe en la tarifa/)).toBeInTheDocument();
    });

    // Contrato #564: sin pendientes no aparece el aviso
    it("does not show the pending message when pendingCount is 0", async () => {
        renderDialog();

        await loadPreview();

        await screen.findByRole("button", { name: CONFIRM });
        expect(screen.queryByText(/sin importe en la tarifa/)).not.toBeInTheDocument();
    });

    // R-TUR-20, R-TUR-21 / Contrato #564: confirmar aplica con las mismas fechas, toast, invalida y cierra
    it("applies with the same dates, shows the toast, invalidates work logs and closes", async () => {
        apiMocks.apply.mockResolvedValue({ ...PREVIEW_RESULT });
        const { invalidateSpy } = renderDialog();
        await loadPreview();

        fireEvent.click(await screen.findByRole("button", { name: CONFIRM }));

        await waitFor(() => expect(apiMocks.apply).toHaveBeenCalledTimes(1));
        expect(apiMocks.apply).toHaveBeenCalledWith(COMPANY_ID, USER_ID, {
            startDate: "2026-01-01",
            endDate: "2026-01-31",
        });

        await waitFor(() => {
            expect(toastMock.toast).toHaveBeenCalledWith(
                expect.objectContaining({ title: "Turnos recalculados: 2" })
            );
        });
        expect(toastMock.toast).not.toHaveBeenCalledWith(
            expect.objectContaining({ variant: "destructive" })
        );

        expect(invalidateSpy).toHaveBeenCalledWith(expect.objectContaining({ queryKey: ["workLogs"] }));
        expect(invalidateSpy).toHaveBeenCalledWith(expect.objectContaining({ queryKey: ["work-logs"] }));

        await waitFor(() => {
            expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
        });
    });

    // Contrato #564: cambiar una fecha descarta la vista previa
    it("discards the preview when a date changes", async () => {
        renderDialog();
        await loadPreview();
        await screen.findByRole("button", { name: CONFIRM });

        fireEvent.change(screen.getByLabelText(TO_LABEL), { target: { value: "2026-01-15" } });

        await waitFor(() => {
            expect(screen.queryByRole("button", { name: CONFIRM })).not.toBeInTheDocument();
        });
        expect(screen.queryByText(/36,00/)).not.toBeInTheDocument();
        expect(apiMocks.apply).not.toHaveBeenCalled();
    });

    // Contrato #564: error de la API en la vista previa -> toast destructivo con el detail
    it("shows a destructive toast with the API detail when the preview fails", async () => {
        apiMocks.preview.mockRejectedValue({
            response: { status: 422, data: { detail: DETAIL } },
        });
        renderDialog();
        openDialog();
        setPeriod("2026-01-31", "2026-01-01");
        fireEvent.click(screen.getByRole("button", { name: PREVIEW }));

        await waitFor(() => {
            const destructive = toastMock.toast.mock.calls.find(
                ([arg]) => arg?.variant === "destructive"
            );
            expect(destructive).toBeDefined();
            expect(JSON.stringify(destructive?.[0])).toContain(DETAIL);
        });
        expect(apiMocks.apply).not.toHaveBeenCalled();
    });

    // R-TUR-21 / Contrato #564: error de la API al aplicar -> toast destructivo con el detail
    it("shows a destructive toast with the API detail when applying fails", async () => {
        apiMocks.apply.mockRejectedValue({
            response: { status: 403, data: { detail: DETAIL } },
        });
        renderDialog();
        await loadPreview();

        fireEvent.click(await screen.findByRole("button", { name: CONFIRM }));

        await waitFor(() => {
            const destructive = toastMock.toast.mock.calls.find(
                ([arg]) => arg?.variant === "destructive"
            );
            expect(destructive).toBeDefined();
            expect(JSON.stringify(destructive?.[0])).toContain(DETAIL);
        });
    });
});
