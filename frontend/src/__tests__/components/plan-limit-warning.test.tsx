import { describe, it, expect, vi } from "vitest";
import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { PlanLimitWarning } from "@/components/company/plan-limit-warning";
import type { PlanLimitConfirmationRequired, PlanLimitHardLimit } from "@/lib/api/v2/types";

const confirmation: PlanLimitConfirmationRequired = {
    code: "plan_limit_confirmation_required",
    plan: "pista_verde",
    role: "worker",
    included: 10,
    projected_count: 11,
    extra_members: 1,
    unit_price: 9,
    extra_cost: 9,
    monthly_total: 138,
    projected_peak_monitors: 11,
    projected_peak_managers: 1,
    pending_invitations: 0,
    upgrade_suggestion: null,
};

const message = "Superas los 10 monitores de tu plan. Este mes se cobrara 9 EUR por cada monitor adicional";

const hardLimit: PlanLimitHardLimit = {
    code: "plan_hard_limit",
    plan: "pista_roja",
    limit: 50,
    contact_plan: "pista_negra",
};

describe("PlanLimitWarning", () => {
    it("muestra el importe adicional, el total previsto y el boton de confirmar", () => {
        render(
            <PlanLimitWarning limit={confirmation} message={message} onConfirm={vi.fn()} onClose={vi.fn()} />
        );

        expect(screen.getByText("Superas el plan Pista Verde")).toBeInTheDocument();
        expect(screen.getByText(message)).toBeInTheDocument();
        expect(screen.getByText(/9,00\s*€/, { selector: "p.text-base" })).toBeInTheDocument();
        expect(screen.getByText(/138,00\s*€/, { selector: "p.text-base" })).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Confirmar y continuar" })).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Cancelar" })).toBeInTheDocument();
    });

    it("muestra las invitaciones pendientes solo cuando hay alguna", () => {
        const { rerender } = render(
            <PlanLimitWarning limit={confirmation} message={message} onConfirm={vi.fn()} onClose={vi.fn()} />
        );
        expect(screen.queryByText(/Invitaciones pendientes/)).not.toBeInTheDocument();

        rerender(
            <PlanLimitWarning
                limit={{ ...confirmation, pending_invitations: 2 }}
                message={message}
                onConfirm={vi.fn()}
                onClose={vi.fn()}
            />
        );
        expect(screen.getByText("Invitaciones pendientes: 2")).toBeInTheDocument();
    });

    it("muestra la sugerencia de upgrade con su texto y sin boton de cambio de plan", () => {
        render(
            <PlanLimitWarning
                limit={{
                    ...confirmation,
                    upgrade_suggestion: { plan: "pista_azul", current_total: 309, upgrade_total: 284 },
                }}
                message={message}
                onConfirm={vi.fn()}
                onClose={vi.fn()}
            />
        );

        expect(screen.getByText(/Te sale más barato Pista Azul/)).toBeInTheDocument();
        expect(screen.getByText(/Contacta con soporte para cambiar de plan/)).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /cambiar de plan/i })).not.toBeInTheDocument();
    });

    it("con plan_hard_limit no ofrece confirmar y menciona Pista Negra", () => {
        render(
            <PlanLimitWarning
                limit={hardLimit}
                message="Has superado el limite de 50 monitores del plan Pista Roja"
                onConfirm={vi.fn()}
                onClose={vi.fn()}
            />
        );

        expect(screen.queryByRole("button", { name: "Confirmar y continuar" })).not.toBeInTheDocument();
        expect(screen.getByText(/Pista Negra/)).toBeInTheDocument();
        // Dos botones "Cerrar": el del pie y la X del dialogo.
        expect(screen.getAllByRole("button", { name: "Cerrar" })).toHaveLength(2);
    });

    it("pulsar confirmar llama al callback y no cierra por si solo", () => {
        const onConfirm = vi.fn();
        const onClose = vi.fn();
        render(<PlanLimitWarning limit={confirmation} message={message} onConfirm={onConfirm} onClose={onClose} />);

        fireEvent.click(screen.getByRole("button", { name: "Confirmar y continuar" }));

        expect(onConfirm).toHaveBeenCalledTimes(1);
        expect(onClose).not.toHaveBeenCalled();
    });

    it("cancelar llama a onClose", () => {
        const onClose = vi.fn();
        render(<PlanLimitWarning limit={confirmation} message={message} onConfirm={vi.fn()} onClose={onClose} />);

        fireEvent.click(screen.getByRole("button", { name: "Cancelar" }));

        expect(onClose).toHaveBeenCalledTimes(1);
    });

    it("sin limite no renderiza nada", () => {
        render(<PlanLimitWarning limit={null} message="" onConfirm={vi.fn()} onClose={vi.fn()} />);

        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
});
