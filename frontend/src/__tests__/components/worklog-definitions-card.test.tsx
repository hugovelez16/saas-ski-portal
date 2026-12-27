import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { WorklogDefinitionsCard } from "@/components/profile/worklog-definitions-card";
import { getWorklogDefinitionsUsage, updateWorklogDefinitions } from "@/lib/api/companies";

const { toast } = vi.hoisted(() => ({ toast: vi.fn() }));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast }),
}));

vi.mock("@/lib/api/companies", () => ({
    getWorklogDefinitionsUsage: vi.fn(),
    updateWorklogDefinitions: vi.fn(),
}));

const mockedUsage = vi.mocked(getWorklogDefinitionsUsage);
const mockedUpdate = vi.mocked(updateWorklogDefinitions);

const DEFINITIONS = {
    particular: { label: "Particular", unit: "hours", options: [], is_active: true },
};

function renderCard(worklogDefinitions: Record<string, any> = DEFINITIONS) {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
    render(
        <QueryClientProvider client={queryClient}>
            <WorklogDefinitionsCard companyId="c-1" worklogDefinitions={worklogDefinitions} />
        </QueryClientProvider>,
    );
    return { invalidateSpy };
}

// #556: con tipos definidos el desplegable arranca cerrado
function openAccordion() {
    fireEvent.click(screen.getByRole("button", { name: "Tipos de turno y pluses" }));
}

describe("WorklogDefinitionsCard (#466)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockedUsage.mockResolvedValue({});
        mockedUpdate.mockResolvedValue({ worklog_definitions: DEFINITIONS } as any);
    });

    // Issue #466: la tarjeta carga el uso de los tipos y pinta el builder existente
    it("muestra el titulo, carga el uso de la empresa y pinta el builder", async () => {
        renderCard();
        openAccordion();

        expect(screen.getByText("Tipos de turno y pluses")).toBeInTheDocument();
        expect(mockedUsage).toHaveBeenCalledWith("c-1");
        expect(await screen.findByRole("button", { name: /guardar tipos de turno/i })).toBeInTheDocument();
        expect(screen.getByDisplayValue("Particular")).toBeInTheDocument();
    });

    // Issue #466: anadir plus con Enter y guardar envia las opciones al endpoint
    it("anade un plus con Enter, guarda con updateWorklogDefinitions y muestra toast de exito", async () => {
        renderCard();
        openAccordion();
        await screen.findByRole("button", { name: /guardar tipos de turno/i });

        const input = screen.getByPlaceholderText("Ej: Nocturnidad");
        fireEvent.change(input, { target: { value: "Nocturnidad" } });
        fireEvent.keyDown(input, { key: "Enter" });
        expect(screen.getByText("Nocturnidad")).toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: /guardar tipos de turno/i }));

        await waitFor(() =>
            expect(mockedUpdate).toHaveBeenCalledWith(
                "c-1",
                expect.objectContaining({
                    particular: expect.objectContaining({ options: [{ name: "Nocturnidad", per_unit: false }] }),
                }),
            ),
        );
        await waitFor(() => expect(toast).toHaveBeenCalledWith({ title: "Tipos de turno guardados" }));
    });

    // Issue #466: tras guardar se invalidan la empresa y el uso de tipos
    it("tras guardar invalida las queries de company y worklogUsage de la empresa", async () => {
        const { invalidateSpy } = renderCard();
        openAccordion();
        await screen.findByRole("button", { name: /guardar tipos de turno/i });

        // Issue #547: Guardar exige un cambio previo (aqui, un plus nuevo)
        const input = screen.getByPlaceholderText("Ej: Nocturnidad");
        fireEvent.change(input, { target: { value: "Festivo" } });
        fireEvent.keyDown(input, { key: "Enter" });
        fireEvent.click(screen.getByRole("button", { name: /guardar tipos de turno/i }));

        await waitFor(() => expect(toast).toHaveBeenCalledWith({ title: "Tipos de turno guardados" }));
        expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["company", "c-1"] });
        expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["worklogUsage", "c-1"] });
        expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["companyManagerSettings", "c-1"] });
        expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["companiesDetailed"] });
        // Al borrar un tipo el servidor limpia sus tarifas: el formulario de tarifas debe recargarlas.
        expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["rates", "c-1"] });
    });

    // Issue #466: si el guardado falla no hay toast de exito; el error lo muestra el interceptor global
    it("si el guardado falla no muestra toast ni invalida queries", async () => {
        mockedUpdate.mockRejectedValueOnce(new Error("fallo de red"));
        const { invalidateSpy } = renderCard();
        openAccordion();
        await screen.findByRole("button", { name: /guardar tipos de turno/i });

        // Issue #547: Guardar exige un cambio previo (aqui, un plus nuevo)
        const input = screen.getByPlaceholderText("Ej: Nocturnidad");
        fireEvent.change(input, { target: { value: "Festivo" } });
        fireEvent.keyDown(input, { key: "Enter" });
        fireEvent.click(screen.getByRole("button", { name: /guardar tipos de turno/i }));

        await waitFor(() => expect(mockedUpdate).toHaveBeenCalledTimes(1));
        await act(async () => {
            await new Promise((resolve) => setTimeout(resolve, 10));
        });
        expect(toast).not.toHaveBeenCalledWith({ title: "Tipos de turno guardados" });
        expect(toast).not.toHaveBeenCalled();
        expect(invalidateSpy).not.toHaveBeenCalledWith({ queryKey: ["company", "c-1"] });
    });

    // R-EMP-41: con turnos registrados el tipo solo se desactiva, no se borra
    it("un tipo con work_logs_count > 0 tiene el boton de eliminar deshabilitado", async () => {
        mockedUsage.mockResolvedValue({ particular: { work_logs_count: 2, member_rates_count: 1 } } as any);
        renderCard();
        openAccordion();

        await waitFor(() =>
            expect(screen.getByRole("button", { name: /eliminar tipo particular/i })).toBeDisabled(),
        );
    });

    // R-EMP-41: sin turnos registrados el tipo se puede borrar
    it("un tipo sin turnos registrados tiene el boton de eliminar habilitado", async () => {
        mockedUsage.mockResolvedValue({ particular: { work_logs_count: 0, member_rates_count: 0 } } as any);
        renderCard();
        openAccordion();

        await waitFor(() => expect(mockedUsage).toHaveBeenCalledWith("c-1"));
        expect(await screen.findByRole("button", { name: /eliminar tipo particular/i })).toBeEnabled();
    });

    // #556: con tipos definidos el desplegable va cerrado para dejar las tarifas a la vista
    it("arranca cerrado cuando la empresa ya tiene tipos de turno", () => {
        renderCard();

        const trigger = screen.getByRole("button", { name: "Tipos de turno y pluses" });
        expect(trigger).toHaveAttribute("aria-expanded", "false");
        expect(screen.queryByRole("button", { name: /guardar tipos de turno/i })).not.toBeInTheDocument();
    });

    // #556: sin tipos (empresa recien creada) el primer paso no queda escondido
    it("arranca abierto cuando la empresa no tiene tipos de turno", async () => {
        renderCard({});

        expect(screen.getByRole("button", { name: "Tipos de turno y pluses" })).toHaveAttribute("aria-expanded", "true");
        expect(await screen.findByRole("button", { name: /guardar tipos de turno/i })).toBeInTheDocument();
    });

    // Issue #597: plegar el acordeon no descarta un plus anadido y sin guardar
    it("conserva un plus anadido sin guardar al plegar y volver a desplegar el acordeon", async () => {
        renderCard();
        openAccordion();
        await screen.findByRole("button", { name: /guardar tipos de turno/i });

        const input = screen.getByPlaceholderText("Ej: Nocturnidad");
        fireEvent.change(input, { target: { value: "Nocturnidad" } });
        fireEvent.keyDown(input, { key: "Enter" });
        expect(screen.getByText("Nocturnidad")).toBeInTheDocument();

        openAccordion(); // plegar
        openAccordion(); // desplegar

        expect(screen.getByRole("button", { name: "Tipos de turno y pluses" })).toHaveAttribute("aria-expanded", "true");
        expect(screen.getByText("Nocturnidad")).toBeInTheDocument();
    });

    // Issue #597: con el acordeon plegado el contenido sigue montado pero no es visible
    it("con el acordeon plegado el contenido queda montado y oculto", async () => {
        renderCard();
        openAccordion();
        await screen.findByRole("button", { name: /guardar tipos de turno/i });

        openAccordion(); // plegar

        expect(screen.getByRole("button", { name: "Tipos de turno y pluses" })).toHaveAttribute("aria-expanded", "false");
        expect(screen.getByPlaceholderText("Ej: Nocturnidad")).not.toBeVisible();
    });
});
