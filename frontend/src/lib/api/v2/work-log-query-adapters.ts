/**
 * Adaptadores de las consultas de turnos y del parte diario: respuestas snake_case de `/api/v2/`
 * -> tipos camelCase de `lib/types` que consume la UI (temporal, igual que `./adapters`).
 *
 * Solo se convierten las claves de cada objeto (un nivel). Las claves de `work_types`
 * (codigos de tipo) y el contenido de cada definicion se entregan tal cual, como en v1.
 * Las claves ausentes siguen ausentes (no se inventan `netAmount` ni `grossAmount`).
 */
import type {
    BillingSummaryItem,
    DailyReportLog,
    DailyReportMember,
    DailyReportResponse,
    WorkLogDayTotals,
    WorkLogReportResponse,
    WorkLogSummary,
    WorkLogTotals,
    WorkLogTypeTotals,
    WorkLogUserTotals,
} from "@/lib/types";
import { fromV2WorkLog } from "./adapters";
import type {
    BillingSummaryItemV2,
    DailyReportResponseV2,
    WorkLogReportResponseV2,
    WorkLogSummaryV2,
} from "./work-log-query-types";

const snakeToCamel = (key: string): string => key.replace(/_([a-z0-9])/g, (_, c: string) => c.toUpperCase());

/** Renombra a camelCase solo las claves del nivel superior de `obj`. */
const camelKeys = <T>(obj: Record<string, any>): T => {
    const out: Record<string, any> = {};
    for (const [key, value] of Object.entries(obj)) {
        out[snakeToCamel(key)] = value;
    }
    return out as T;
};

/** Resumen de `/v2/work-logs/summary` -> `WorkLogSummary`; cada desglose se convierte a nivel superior. */
export const fromV2WorkLogSummary = (summary: WorkLogSummaryV2): WorkLogSummary => ({
    startDate: summary.start_date,
    endDate: summary.end_date,
    totals: camelKeys<WorkLogTotals>(summary.totals),
    byType: summary.by_type.map((row) => camelKeys<WorkLogTypeTotals>(row)),
    byDay: summary.by_day.map((row) => camelKeys<WorkLogDayTotals>(row)),
    byUser: summary.by_user.map((row) => camelKeys<WorkLogUserTotals>(row)),
});

/** Informe de `/v2/work-logs/reports` -> `WorkLogReportResponse` (filas como `WorkLog` camelCase). */
export const fromV2WorkLogReport = (report: WorkLogReportResponseV2): WorkLogReportResponse => ({
    items: report.items.map((log) => fromV2WorkLog(log)),
    total: report.total,
    summary: fromV2WorkLogSummary(report.summary),
});

/** Fila de facturacion de `/v2/work-logs/billing-summary` -> `BillingSummaryItem`. */
export const fromV2BillingSummaryItem = (item: BillingSummaryItemV2): BillingSummaryItem =>
    camelKeys<BillingSummaryItem>(item);

/**
 * Parte diario de `/v2/companies/{id}/daily-report` -> `DailyReportResponse`.
 * `work_types` pasa sin tocar: sus claves son codigos de tipo y su contenido no se convierte.
 */
export const fromV2DailyReport = (report: DailyReportResponseV2): DailyReportResponse => ({
    companyId: report.company_id,
    date: report.date,
    members: report.members.map((member) => camelKeys<DailyReportMember>(member)),
    workTypes: report.work_types,
    logs: report.logs.map((log) => camelKeys<DailyReportLog>(log)),
});
