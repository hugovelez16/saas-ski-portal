import api from "@/lib/api";

// Contrato v2 (#281): la API responde en snake_case y los importes llegan calculados desde el backend.
// El frontend solo los muestra; no calcula precios.

/** Tipo de plan: commercial (tarifa de la aplicacion), custom (a medida, sin importe calculado) o none (sin plan). */
export type UsagePlanKind = "commercial" | "custom" | "none";

/** Consumo del mes de una empresa. `month` es YYYY-MM. Los nulls indican dato no disponible, no cero. */
export interface UsagePanel {
    month: string;
    plan: string | null;
    plan_kind: UsagePlanKind;
    monthly_fee: number | null;
    included_monitors: number | null;
    /** null equivale a responsables ilimitados en planes comerciales. */
    included_managers: number | null;
    peak_monitors: number | null;
    peak_managers: number | null;
    extra_monitors: number | null;
    extra_managers: number | null;
    extra_cost: number | null;
    /** Importe previsto sin IVA. */
    estimated_total: number | null;
}

/** Fila del informe de administracion: una escuela por fila. `month_active` null significa sin definir. */
export interface UsageReportRow {
    company_id: string;
    company_name: string;
    plan: string | null;
    plan_kind: UsagePlanKind;
    month_active: boolean | null;
    peak_monitors: number | null;
    peak_managers: number | null;
}

export interface UsageReport {
    month: string;
    rows: UsageReportRow[];
}

/** GET /v2/companies/{companyId}/usage. Consumo del mes en curso de la empresa indicada. */
export const getCompanyUsage = async (companyId: string): Promise<UsagePanel> => {
    const response = await api.get<UsagePanel>(`/v2/companies/${companyId}/usage`);
    return response.data;
};

/** GET /v2/admin/usage-report?month=YYYY-MM. Solo administracion de plataforma. */
export const getUsageReport = async (month: string): Promise<UsageReport> => {
    const response = await api.get<UsageReport>("/v2/admin/usage-report", { params: { month } });
    return response.data;
};
