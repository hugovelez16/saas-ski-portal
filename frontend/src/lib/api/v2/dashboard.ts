import api from "@/lib/api";
import type { DashboardSummaryResponse } from "@/lib/types";
import type { DashboardSummaryResponseV2 } from "./dashboard-types";
import { fromV2DashboardSummary } from "./dashboard-adapters";

/**
 * Resumen del dashboard del manager desde GET /v2/companies/{companyId}/dashboard-summary.
 * startDate y endDate (YYYY-MM-DD) se envian como start_date y end_date solo cuando vienen.
 */
export const getCompanyDashboardSummary = async (
    companyId: string,
    params?: { startDate?: string; endDate?: string }
): Promise<DashboardSummaryResponse> => {
    const queryParams: Record<string, string> = {};
    if (params?.startDate) queryParams.start_date = params.startDate;
    if (params?.endDate) queryParams.end_date = params.endDate;

    const response = await api.get<DashboardSummaryResponseV2>(`/v2/companies/${companyId}/dashboard-summary`, {
        params: queryParams,
    });
    return fromV2DashboardSummary(response.data);
};
