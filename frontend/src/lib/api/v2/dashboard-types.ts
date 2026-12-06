/**
 * Formas snake_case de `GET /api/v2/companies/{company_id}/dashboard-summary`.
 * Se convierten a `DashboardSummaryResponse` (camelCase de `lib/types`) en `./dashboard-adapters.ts`.
 */

export interface DashboardPeriodMetricsV2 {
    total_hours: number;
    total_net: number;
    total_gross: number;
    unique_days: number;
    total_logs: number;
    active_members_count: number;
}

export interface DashboardTodayMemberV2 {
    user_id: string;
    first_name: string | null;
    last_name: string | null;
    email: string | null;
    role: string;
    hours: number;
    logs_count: number;
}

export interface DashboardTodayMetricsV2 {
    today_hours: number;
    today_logs_count: number;
    today_active_members_count: number;
    today_active_members: DashboardTodayMemberV2[];
}

export interface DashboardTypeBreakdownV2 {
    type: string;
    label: string;
    unit: string;
    hours: number;
    net: number;
    gross: number;
    count: number;
}

export interface DashboardDailyBreakdownV2 {
    date: string;
    day_of_week: number;
    day_name: string;
    hours: number;
    net: number;
    gross: number;
    count: number;
}

export interface DashboardWorkerSummaryV2 {
    user_id: string;
    first_name: string | null;
    last_name: string | null;
    email: string | null;
    role: string;
    sort_order: number;
    is_active: boolean;
    total_hours: number;
    total_net: number;
    total_gross: number;
    unique_days: number;
    logs_count: number;
    /** Claves: codigos de tipo de turno. Se entrega tal cual. */
    types_breakdown: Record<string, number>;
}

/** Respuesta de `GET /v2/companies/{company_id}/dashboard-summary`. */
export interface DashboardSummaryResponseV2 {
    company_id: string;
    company_name: string;
    start_date: string;
    end_date: string;
    period_metrics: DashboardPeriodMetricsV2;
    today_metrics: DashboardTodayMetricsV2;
    type_breakdown: DashboardTypeBreakdownV2[];
    daily_breakdown: DashboardDailyBreakdownV2[];
    workers_summary: DashboardWorkerSummaryV2[];
}
