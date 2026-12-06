/**
 * Consultas de turnos sobre `/api/v2/work-logs` (listados, resumen, informes y facturacion).
 * Mismas firmas y constantes que la antigua `lib/api/work-logs.ts` (v1). Las respuestas
 * snake_case se adaptan a los tipos camelCase de `lib/types` que consume la UI.
 */
import api from "@/lib/api";
import type { BillingSummaryItem, WorkLog, WorkLogReportResponse, WorkLogSummary } from "@/lib/types";
import { fromV2WorkLog } from "./adapters";
import type { WorkLogV2 } from "./types";
import type { BillingSummaryItemV2, WorkLogReportResponseV2, WorkLogSummaryV2 } from "./work-log-query-types";
import {
    fromV2BillingSummaryItem,
    fromV2WorkLogReport,
    fromV2WorkLogSummary,
} from "./work-log-query-adapters";

export interface WorkLogsPageParams {
    companyId?: string;
    userId?: string;
    startDate?: string;
    endDate?: string;
    limit?: number;
    skip?: number;
}

export interface WorkLogsPage {
    items: WorkLog[];
    total: number;
}

const DEFAULT_PAGE_SIZE = 500;
const DEFAULT_MAX_ROWS = 20000;

export const getWorkLogs = async (params?: WorkLogsPageParams): Promise<WorkLog[]> => {
    const apiParams = {
        company_id: params?.companyId,
        user_id: params?.userId,
        start_date: params?.startDate,
        end_date: params?.endDate,
        limit: params?.limit,
        skip: params?.skip
    };
    const response = await api.get<WorkLogV2[]>("/v2/work-logs", { params: apiParams });
    return response.data.map((log) => fromV2WorkLog(log));
};

/**
 * Una pagina de turnos y el total de filas que cumplen los filtros (cabecera X-Total-Count).
 * Lanza error si la cabecera no llega: nunca se asume un total.
 */
export const getWorkLogsPage = async (params?: WorkLogsPageParams): Promise<WorkLogsPage> => {
    const apiParams = {
        company_id: params?.companyId,
        user_id: params?.userId,
        start_date: params?.startDate,
        end_date: params?.endDate,
        limit: params?.limit,
        skip: params?.skip
    };
    const response = await api.get<WorkLogV2[]>("/v2/work-logs", { params: apiParams });
    const raw = response.headers?.["x-total-count"];
    const total = Number(raw);
    if (raw === undefined || raw === null || raw === "" || !Number.isFinite(total)) {
        throw new Error("Cabecera X-Total-Count ausente en la respuesta de /v2/work-logs");
    }
    return { items: response.data.map((log) => fromV2WorkLog(log)), total };
};

/**
 * Descarga todas las filas que cumplen los filtros, paginando de `pageSize` en `pageSize`
 * hasta el total. Uso: detalle de filas (exportaciones, calendario). NUNCA para sumar:
 * los totales salen de getWorkLogSummary.
 * Si el total supera `maxRows` lanza un Error (no trunca en silencio).
 */
export const getAllWorkLogs = async (
    params?: Omit<WorkLogsPageParams, "limit" | "skip">,
    opts?: { pageSize?: number; maxRows?: number }
): Promise<WorkLog[]> => {
    const pageSize = opts?.pageSize ?? DEFAULT_PAGE_SIZE;
    const maxRows = opts?.maxRows ?? DEFAULT_MAX_ROWS;
    const rows: WorkLog[] = [];
    let skip = 0;

    while (true) {
        const page = await getWorkLogsPage({ ...params, limit: pageSize, skip });
        if (page.total > maxRows) {
            throw new Error(
                `Demasiados registros para descargarlos completos: ${page.total} (maximo ${maxRows}). Reduce el rango de fechas.`
            );
        }
        rows.push(...page.items);
        skip += page.items.length;
        if (page.items.length < pageSize || rows.length >= page.total) break;
    }

    return rows;
};

/**
 * Totales, desgloses por tipo, dia y trabajador calculados por el backend sobre el rango completo.
 * Un worker solo recibe sus propios datos.
 */
export const getWorkLogSummary = async (params: {
    companyId?: string;
    userId?: string;
    startDate: string;
    endDate: string;
}): Promise<WorkLogSummary> => {
    const apiParams = {
        company_id: params.companyId,
        user_id: params.userId,
        start_date: params.startDate,
        end_date: params.endDate
    };
    const response = await api.get<WorkLogSummaryV2>("/v2/work-logs/summary", { params: apiParams });
    return fromV2WorkLogSummary(response.data);
};

export interface WorkLogReportParams {
    companyId?: string;
    userId?: string;
    startDate: string;
    endDate: string;
    skip?: number;
    limit?: number;
    includeLogs?: boolean;
}

/**
 * Una pagina de datos de informe (resumen + filas) desde GET /v2/work-logs/reports.
 * Exige modulo 'reports' en backend (salvo PA actuando).
 */
export const getWorkLogReport = async (params: WorkLogReportParams): Promise<WorkLogReportResponse> => {
    const apiParams = {
        company_id: params.companyId,
        user_id: params.userId,
        start_date: params.startDate,
        end_date: params.endDate,
        skip: params.skip,
        limit: params.limit,
        include_logs: params.includeLogs,
    };
    const response = await api.get<WorkLogReportResponseV2>("/v2/work-logs/reports", { params: apiParams });
    return fromV2WorkLogReport(response.data);
};

/**
 * Descarga el informe completo (summary + todas las filas paginadas) desde GET /v2/work-logs/reports.
 * Si includeLogs es false solo hace una peticion y devuelve items vacio junto al summary.
 */
export const getAllWorkLogReport = async (
    params: Omit<WorkLogReportParams, "skip" | "limit">,
    opts?: { pageSize?: number; maxRows?: number }
): Promise<WorkLogReportResponse> => {
    if (params.includeLogs === false) {
        return getWorkLogReport({ ...params, includeLogs: false });
    }

    const pageSize = opts?.pageSize ?? DEFAULT_PAGE_SIZE;
    const maxRows = opts?.maxRows ?? DEFAULT_MAX_ROWS;
    const items: WorkLog[] = [];
    let skip = 0;

    const firstPage = await getWorkLogReport({ ...params, limit: pageSize, skip: 0, includeLogs: true });
    if (firstPage.total > maxRows) {
        throw new Error(
            `Demasiados registros para descargarlos completos: ${firstPage.total} (maximo ${maxRows}). Reduce el rango de fechas.`
        );
    }
    items.push(...firstPage.items);
    skip += firstPage.items.length;

    while (firstPage.items.length >= pageSize && items.length < firstPage.total) {
        const page = await getWorkLogReport({ ...params, limit: pageSize, skip, includeLogs: true });
        if (page.items.length === 0) break;
        items.push(...page.items);
        skip += page.items.length;
    }

    return {
        items,
        total: firstPage.total,
        summary: firstPage.summary,
    };
};

export const getBillingSummary = async (params: {
    companyId: string;
    startDate?: string;
    endDate?: string;
}): Promise<BillingSummaryItem[]> => {
    const apiParams = {
        company_id: params.companyId,
        start_date: params.startDate,
        end_date: params.endDate
    };
    const response = await api.get<BillingSummaryItemV2[]>("/v2/work-logs/billing-summary", { params: apiParams });
    return response.data.map((item) => fromV2BillingSummaryItem(item));
};
