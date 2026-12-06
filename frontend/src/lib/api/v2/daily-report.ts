import api from "@/lib/api";
import type { DailyReportResponse } from "@/lib/types";
import type { DailyReportResponseV2 } from "./work-log-query-types";
import { fromV2DailyReport } from "./work-log-query-adapters";

/**
 * Parte diario de un dia (date: YYYY-MM-DD) desde GET /v2/companies/{companyId}/daily-report.
 * Los importes solo vienen a manager y platform admin.
 */
export const getDailyReport = async (companyId: string, date: string): Promise<DailyReportResponse> => {
    const response = await api.get<DailyReportResponseV2>(`/v2/companies/${companyId}/daily-report`, {
        params: { date }
    });
    return fromV2DailyReport(response.data);
};
