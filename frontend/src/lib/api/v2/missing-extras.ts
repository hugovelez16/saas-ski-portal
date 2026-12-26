import api from "@/lib/api";

// Issue #564: recalculo de turnos con un plus marcado sin importe.
// Contrato: POST /v2/companies/{company_id}/members/{user_id}/work-logs/recalculate-missing-extras[/preview].
// El cuerpo se envia en snake_case; la respuesta se convierte a camelCase.

export interface MissingExtrasRecalculationItem {
    workLogId: string;
    type: string;
    startDate: string;
    endDate: string;
    /** Pluses que se incorporan al turno. */
    extras: string[];
    currentNetAmount: number;
    currentGrossAmount: number;
    newNetAmount: number;
    newGrossAmount: number;
}

/** Resultado de la vista previa o de la aplicacion. No hay total neto (R-TAR-30). */
export interface MissingExtrasRecalculation {
    items: MissingExtrasRecalculationItem[];
    count: number;
    pendingCount: number;
    currentGrossTotal: number;
    newGrossTotal: number;
}

export interface MissingExtrasPeriod {
    /** YYYY-MM-DD */
    startDate: string;
    /** YYYY-MM-DD */
    endDate: string;
}

/** Forma de la respuesta tal como llega del backend (snake_case). */
interface MissingExtrasRecalculationWire {
    items: Array<{
        work_log_id: string;
        type: string;
        start_date: string;
        end_date: string;
        extras: string[];
        current_net_amount: number;
        current_gross_amount: number;
        new_net_amount: number;
        new_gross_amount: number;
    }>;
    count: number;
    pending_count: number;
    current_gross_total: number;
    new_gross_total: number;
}

const basePath = (companyId: string, userId: string) =>
    `/v2/companies/${companyId}/members/${userId}/work-logs/recalculate-missing-extras`;

const toBody = (period: MissingExtrasPeriod) => ({
    start_date: period.startDate,
    end_date: period.endDate,
});

const fromWire = (data: MissingExtrasRecalculationWire): MissingExtrasRecalculation => ({
    items: data.items.map((item) => ({
        workLogId: item.work_log_id,
        type: item.type,
        startDate: item.start_date,
        endDate: item.end_date,
        extras: item.extras,
        currentNetAmount: item.current_net_amount,
        currentGrossAmount: item.current_gross_amount,
        newNetAmount: item.new_net_amount,
        newGrossAmount: item.new_gross_amount,
    })),
    count: data.count,
    pendingCount: data.pending_count,
    currentGrossTotal: data.current_gross_total,
    newGrossTotal: data.new_gross_total,
});

/** Vista previa de los turnos que se recalcularian en el periodo. No persiste cambios. */
export const previewMissingExtras = async (
    companyId: string,
    userId: string,
    period: MissingExtrasPeriod,
): Promise<MissingExtrasRecalculation> => {
    const response = await api.post<MissingExtrasRecalculationWire>(
        `${basePath(companyId, userId)}/preview`,
        toBody(period),
    );
    return fromWire(response.data);
};

/** Aplica el recalculo a los turnos del periodo que tienen un plus pendiente con importe. */
export const applyMissingExtras = async (
    companyId: string,
    userId: string,
    period: MissingExtrasPeriod,
): Promise<MissingExtrasRecalculation> => {
    const response = await api.post<MissingExtrasRecalculationWire>(basePath(companyId, userId), toBody(period));
    return fromWire(response.data);
};
