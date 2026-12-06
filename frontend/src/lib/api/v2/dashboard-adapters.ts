/**
 * Adaptador del resumen del dashboard del manager: respuesta snake_case de
 * `/api/v2/companies/{id}/dashboard-summary` -> `DashboardSummaryResponse` camelCase de `lib/types`.
 *
 * Mapeo explicito campo a campo (no por nivel) para que cada clave quede declarada.
 * `types_breakdown` se entrega tal cual: sus claves son codigos de tipo de turno.
 */
import type {
    DashboardDailyBreakdown,
    DashboardPeriodMetrics,
    DashboardSummaryResponse,
    DashboardTodayMember,
    DashboardTodayMetrics,
    DashboardTypeBreakdown,
    DashboardWorkerSummary,
} from "@/lib/types";
import type {
    DashboardDailyBreakdownV2,
    DashboardPeriodMetricsV2,
    DashboardSummaryResponseV2,
    DashboardTodayMemberV2,
    DashboardTodayMetricsV2,
    DashboardTypeBreakdownV2,
    DashboardWorkerSummaryV2,
} from "./dashboard-types";

const fromV2PeriodMetrics = (m: DashboardPeriodMetricsV2): DashboardPeriodMetrics => ({
    totalHours: m.total_hours,
    totalNet: m.total_net,
    totalGross: m.total_gross,
    uniqueDays: m.unique_days,
    totalLogs: m.total_logs,
    activeMembersCount: m.active_members_count,
});

const fromV2TodayMember = (m: DashboardTodayMemberV2): DashboardTodayMember => ({
    userId: m.user_id,
    firstName: m.first_name,
    lastName: m.last_name,
    email: m.email,
    role: m.role,
    hours: m.hours,
    logsCount: m.logs_count,
});

const fromV2TodayMetrics = (m: DashboardTodayMetricsV2): DashboardTodayMetrics => ({
    todayHours: m.today_hours,
    todayLogsCount: m.today_logs_count,
    todayActiveMembersCount: m.today_active_members_count,
    todayActiveMembers: m.today_active_members.map(fromV2TodayMember),
});

const fromV2TypeBreakdown = (row: DashboardTypeBreakdownV2): DashboardTypeBreakdown => ({
    type: row.type,
    label: row.label,
    unit: row.unit,
    hours: row.hours,
    net: row.net,
    gross: row.gross,
    count: row.count,
});

const fromV2DailyBreakdown = (row: DashboardDailyBreakdownV2): DashboardDailyBreakdown => ({
    date: row.date,
    dayOfWeek: row.day_of_week,
    dayName: row.day_name,
    hours: row.hours,
    net: row.net,
    gross: row.gross,
    count: row.count,
});

const fromV2WorkerSummary = (row: DashboardWorkerSummaryV2): DashboardWorkerSummary => ({
    userId: row.user_id,
    firstName: row.first_name,
    lastName: row.last_name,
    email: row.email,
    role: row.role,
    sortOrder: row.sort_order,
    isActive: row.is_active,
    totalHours: row.total_hours,
    totalNet: row.total_net,
    totalGross: row.total_gross,
    uniqueDays: row.unique_days,
    logsCount: row.logs_count,
    typesBreakdown: row.types_breakdown,
});

/** `GET /v2/companies/{id}/dashboard-summary` -> `DashboardSummaryResponse`. */
export const fromV2DashboardSummary = (summary: DashboardSummaryResponseV2): DashboardSummaryResponse => ({
    companyId: summary.company_id,
    companyName: summary.company_name,
    startDate: summary.start_date,
    endDate: summary.end_date,
    periodMetrics: fromV2PeriodMetrics(summary.period_metrics),
    todayMetrics: fromV2TodayMetrics(summary.today_metrics),
    typeBreakdown: summary.type_breakdown.map(fromV2TypeBreakdown),
    dailyBreakdown: summary.daily_breakdown.map(fromV2DailyBreakdown),
    workersSummary: summary.workers_summary.map(fromV2WorkerSummary),
});
