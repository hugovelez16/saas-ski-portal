import api from "@/lib/api";

/** Mes natural activo/inactivo de una empresa (snake_case, como responde la API). `month` es YYYY-MM-01. */
export interface CompanyPlanMonth {
    month: string;
    is_active: boolean;
    updated_at: string;
}

/** GET /v2/admin/companies/{companyId}/plan-months. Solo devuelve los meses fijados alguna vez, orden ascendente. */
export const listCompanyPlanMonths = async (companyId: string): Promise<CompanyPlanMonth[]> => {
    const response = await api.get<CompanyPlanMonth[]>(`/v2/admin/companies/${companyId}/plan-months`);
    return response.data;
};

/**
 * PUT /v2/admin/companies/{companyId}/plan-months/{month}.
 * `month` es el dia 1 del mes en formato YYYY-MM-01. El error lo muestra el componente (silent evita el toast duplicado).
 */
export const setCompanyPlanMonth = async (
    companyId: string,
    month: string,
    isActive: boolean,
): Promise<CompanyPlanMonth> => {
    const response = await api.put<CompanyPlanMonth>(
        `/v2/admin/companies/${companyId}/plan-months/${month}`,
        { is_active: isActive },
        { meta: { silent: true } },
    );
    return response.data;
};
