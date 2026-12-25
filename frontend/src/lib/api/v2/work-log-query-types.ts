/**
 * Formas snake_case de las consultas de turnos de `/api/v2/work-logs` (summary, reports,
 * billing-summary) y del parte diario de `/api/v2/companies/{id}/daily-report`.
 * Se convierten a los tipos camelCase de `lib/types` en `./work-log-query-adapters.ts`.
 */
import type { WorklogOption } from "@/lib/worklog-definitions";
import type { WorkLogV2 } from "./types";

export interface WorkLogTotalsV2 {
    logs_count: number;
    total_hours: number;
    total_days: number;
    fixed_count: number;
    total_net: number;
    total_gross: number;
    unique_days: number;
    active_users: number;
}

export interface WorkLogTypeTotalsV2 {
    type: string;
    unit: string;
    logs_count: number;
    hours: number;
    net: number;
    gross: number;
}

export interface WorkLogDayTotalsV2 {
    date: string;
    logs_count: number;
    hours: number;
    net: number;
    gross: number;
}

export interface WorkLogUserTotalsV2 {
    user_id: string;
    first_name: string | null;
    last_name: string | null;
    email: string | null;
    logs_count: number;
    hours: number;
    net: number;
    gross: number;
    unique_days: number;
}

/** Respuesta de `GET /v2/work-logs/summary` (y `summary` de `/reports`). */
export interface WorkLogSummaryV2 {
    start_date: string;
    end_date: string;
    totals: WorkLogTotalsV2;
    by_type: WorkLogTypeTotalsV2[];
    by_day: WorkLogDayTotalsV2[];
    by_user: WorkLogUserTotalsV2[];
}

/** Respuesta de `GET /v2/work-logs/reports`. */
export interface WorkLogReportResponseV2 {
    items: WorkLogV2[];
    total: number;
    summary: WorkLogSummaryV2;
}

/** Fila de `GET /v2/work-logs/billing-summary`. */
export interface BillingSummaryItemV2 {
    user_id: string;
    first_name: string | null;
    last_name: string | null;
    email: string;
    type: string | null;
    total_hours: number;
    total_net: number;
    total_gross: number;
    unique_days: number;
    logs_count: number;
    is_active?: boolean;
    user_total_net?: number | null;
}

export interface DailyReportMemberV2 {
    user_id: string;
    first_name: string | null;
    last_name: string | null;
    role: string;
    is_active: boolean;
    sort_order: number;
}

/** Turno del parte diario. El worker no recibe `net_amount` ni `gross_amount`: esas claves no existen. */
export interface DailyReportLogV2 {
    id: string;
    user_id: string;
    company_id: string;
    type: string;
    start_date: string;
    end_date: string;
    start_time: string | null;
    end_time: string | null;
    duration: number | null;
    description: string | null;
    net_amount?: number | null;
    gross_amount?: number | null;
}

/** Definicion de un tipo de turno tal cual la devuelve el backend (mismo contenido que en v1). */
export interface DailyReportWorkTypeV2 {
    label: string;
    unit: string;
    options?: Array<string | WorklogOption>;
    is_active?: boolean;
    [key: string]: unknown;
}

/** Respuesta de `GET /v2/companies/{id}/daily-report`. */
export interface DailyReportResponseV2 {
    company_id: string;
    date: string;
    members: DailyReportMemberV2[];
    work_types: Record<string, DailyReportWorkTypeV2>;
    logs: DailyReportLogV2[];
}
