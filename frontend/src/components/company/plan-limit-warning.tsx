"use client";

import React from "react";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import type { PlanLimitConfirmationRequired, PlanLimitInfo } from "@/lib/api/v2/types";
import { formatCurrency } from "@/lib/utils";

export interface PlanLimitWarningProps {
    /** Payload `plan_limit` del 409. `null` cierra el dialogo. */
    limit: PlanLimitInfo | null;
    /** Mensaje `detail` del backend, mostrado tal cual como texto. */
    message: string;
    isSubmitting?: boolean;
    onConfirm: () => void;
    onClose: () => void;
}

const PLAN_NAMES: Record<string, string> = {
    pista_verde: "Pista Verde",
    pista_azul: "Pista Azul",
    pista_roja: "Pista Roja",
    pista_negra: "Pista Negra",
};

function planName(plan: string): string {
    return PLAN_NAMES[plan] ?? plan;
}

function ConfirmationBody({ limit }: { limit: PlanLimitConfirmationRequired }) {
    const roleLabel = limit.role === "manager" ? "responsables" : "monitores";
    return (
        <div className="space-y-3 py-2 text-sm">
            <div className="grid grid-cols-2 gap-3 rounded-md border bg-slate-50 p-3 dark:bg-slate-900/50">
                <div>
                    <p className="text-xs font-medium text-muted-foreground">Coste adicional del mes</p>
                    <p className="text-base font-semibold text-indigo-600 dark:text-indigo-400" data-sensitive>
                        {formatCurrency(limit.extra_cost)}
                    </p>
                    <p className="text-xs text-muted-foreground">
                        {limit.extra_members} {roleLabel} extra a <span data-sensitive>{formatCurrency(limit.unit_price)}</span> cada uno
                    </p>
                </div>
                <div>
                    <p className="text-xs font-medium text-muted-foreground">Total previsto del mes</p>
                    <p className="text-base font-semibold" data-sensitive data-selectable>{formatCurrency(limit.monthly_total)}</p>
                    <p className="text-xs text-muted-foreground">Plan {planName(limit.plan)}</p>
                </div>
            </div>

            <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
                {limit.pending_invitations > 0 && (
                    <li>Invitaciones pendientes: {limit.pending_invitations}</li>
                )}
                <li>
                    Pico previsto: {limit.projected_peak_monitors} monitores y {limit.projected_peak_managers}{" "}
                    responsables
                </li>
            </ul>

            {limit.upgrade_suggestion && (
                <p className="rounded-md border border-amber-200 bg-amber-50 p-3 text-amber-800">
                    Te sale más barato {planName(limit.upgrade_suggestion.plan)}:{" "}
                    <span data-sensitive>{formatCurrency(limit.upgrade_suggestion.upgrade_total)}</span>/mes frente a{" "}
                    <span data-sensitive>{formatCurrency(limit.upgrade_suggestion.current_total)}</span>/mes con adicionales. Contacta con
                    soporte para cambiar de plan.
                </p>
            )}
        </div>
    );
}

/**
 * Aviso antes de superar los monitores o responsables incluidos del plan.
 * Con `plan_limit_confirmation_required` permite confirmar el cargo extra; con
 * `plan_hard_limit` solo informa del limite y del plan de contacto.
 */
export function PlanLimitWarning({ limit, message, isSubmitting = false, onConfirm, onClose }: PlanLimitWarningProps) {
    if (!limit) return null;

    const isHardLimit = limit.code === "plan_hard_limit";
    const title = isHardLimit
        ? `Límite del plan ${planName(limit.plan)}`
        : `Superas el plan ${planName(limit.plan)}`;

    return (
        <Dialog open={true} onOpenChange={(isOpen) => !isOpen && !isSubmitting && onClose()}>
            <DialogContent variant="alert" className="sm:max-w-[480px]">
                <DialogHeader>
                    <DialogTitle>{title}</DialogTitle>
                    <DialogDescription data-sensitive>{message}</DialogDescription>
                </DialogHeader>

                {limit.code === "plan_limit_confirmation_required" ? (
                    <ConfirmationBody limit={limit} />
                ) : (
                    <p className="py-2 text-sm text-muted-foreground">
                        Has alcanzado el máximo de {limit.limit} monitores de este plan. Para ampliar el equipo,
                        consulta con soporte el plan {planName(limit.contact_plan)}.
                    </p>
                )}

                <DialogFooter>
                    {isHardLimit ? (
                        <Button type="button" onClick={onClose}>
                            Cerrar
                        </Button>
                    ) : (
                        <>
                            <Button type="button" variant="outline" onClick={onClose} disabled={isSubmitting}>
                                Cancelar
                            </Button>
                            <Button type="button" onClick={onConfirm} disabled={isSubmitting}>
                                {isSubmitting ? "Confirmando..." : "Confirmar y continuar"}
                            </Button>
                        </>
                    )}
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}
