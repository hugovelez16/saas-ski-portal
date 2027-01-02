import api from "@/lib/api";
import type { WorkLog, WorkLogBulkCreate, WorkLogCreate, WorkLogRecalculatePreview } from "@/lib/types";
import type { WorkLogRecalculatePreviewV2, WorkLogV2 } from "./types";
import { fromV2RecalculatePreview, fromV2WorkLog, toV2WorkLogInput } from "./adapters";

/** Los dialogos muestran el error en linea: el interceptor no debe lanzar el toast global. */
const SILENT = { meta: { silent: true } };

/** Opciones de recalculo de importes al editar o previsualizar un turno. */
export interface UpdateWorkLogOptions {
    /** Recalcula el importe con las tarifas actuales (solo manager y platform admin). */
    recalculateWithCurrentRates?: boolean;
}

/** POST /v2/work-logs. Entrega y devuelve camelCase (adaptador temporal). */
export const createWorkLog = async (data: WorkLogCreate): Promise<WorkLog> => {
    const response = await api.post<WorkLogV2>("/v2/work-logs", toV2WorkLogInput(data), SILENT);
    return fromV2WorkLog(response.data);
};

/** POST /v2/work-logs/bulk. Devuelve el primer turno creado. */
export const createWorkLogBulk = async (data: WorkLogBulkCreate): Promise<WorkLog> => {
    const response = await api.post<WorkLogV2>("/v2/work-logs/bulk", toV2WorkLogInput(data), SILENT);
    return fromV2WorkLog(response.data);
};

/** POST /v2/work-logs/{id}/recalculate-preview. No persiste cambios. */
export const previewWorkLogRecalculation = async (
    id: string,
    data: Partial<WorkLogCreate> = {},
    applyToGroup: boolean = false,
    options?: UpdateWorkLogOptions
): Promise<WorkLogRecalculatePreview> => {
    const recalculate = options?.recalculateWithCurrentRates ?? true;
    const response = await api.post<WorkLogRecalculatePreviewV2>(
        `/v2/work-logs/${id}/recalculate-preview?apply_to_group=${applyToGroup}&recalculate_with_current_rates=${recalculate}`,
        toV2WorkLogInput(data),
        SILENT
    );
    return fromV2RecalculatePreview(response.data);
};

/** PUT /v2/work-logs/{id} con cuerpo parcial. */
export const updateWorkLog = async (
    id: string,
    data: Partial<WorkLogCreate>,
    applyToGroup: boolean = false,
    options?: UpdateWorkLogOptions
): Promise<WorkLog> => {
    const rateQuery = options?.recalculateWithCurrentRates ? "&recalculate_with_current_rates=true" : "";
    const response = await api.put<WorkLogV2>(
        `/v2/work-logs/${id}?apply_to_group=${applyToGroup}${rateQuery}`,
        toV2WorkLogInput(data),
        SILENT
    );
    return fromV2WorkLog(response.data);
};

/** DELETE /v2/work-logs/{id}. */
export const deleteWorkLog = async (id: string): Promise<void> => {
    await api.delete(`/v2/work-logs/${id}`);
};
