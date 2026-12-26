import api from "@/lib/api";
import { MemberDeleteOut, MemberOut, MemberRoleV2 } from "@/lib/api/v2/types";

/** GET /v2/companies/{companyId}/members. */
export const listMembers = async (
    companyId: string,
    params?: { is_active?: boolean },
    config?: { meta?: { silent?: boolean } }
): Promise<MemberOut[]> => {
    const response = await api.get<MemberOut[]>(`/v2/companies/${companyId}/members`, { params, ...config });
    return response.data;
};

/** GET /v2/companies/{companyId}/members/me: membresia propia (R-ACC-106). */
export const getMyMembership = async (companyId: string, config?: { meta?: { silent?: boolean } }): Promise<MemberOut> => {
    const response = await api.get<MemberOut>(`/v2/companies/${companyId}/members/me`, { ...config });
    return response.data;
};

/** Confirmacion del cargo por superar el limite de monitores o responsables del plan (409 `plan_limit_confirmation_required`). */
export interface OverLimitOptions {
    confirmOverLimit?: boolean;
}

/** POST /v2/companies/{companyId}/members. `confirm_over_limit` solo se envia cuando es true. */
export const addMember = async (companyId: string, email: string, options?: OverLimitOptions): Promise<MemberOut> => {
    const body = { email, ...(options?.confirmOverLimit ? { confirm_over_limit: true } : {}) };
    const response = await api.post<MemberOut>(`/v2/companies/${companyId}/members`, body);
    return response.data;
};

/** DELETE /v2/companies/{companyId}/members/{userId}. */
export const removeMember = async (companyId: string, userId: string): Promise<MemberDeleteOut> => {
    const response = await api.delete<MemberDeleteOut>(`/v2/companies/${companyId}/members/${userId}`);
    return response.data;
};

/** PUT /v2/companies/{companyId}/members/{userId}/status. */
export const setMemberStatus = async (
    companyId: string,
    userId: string,
    isActive: boolean,
    options?: OverLimitOptions
): Promise<MemberOut> => {
    const body = { is_active: isActive, ...(options?.confirmOverLimit ? { confirm_over_limit: true } : {}) };
    const response = await api.put<MemberOut>(`/v2/companies/${companyId}/members/${userId}/status`, body);
    return response.data;
};

/** PUT /v2/companies/{companyId}/members/{userId}/role. `confirm_over_limit` solo se envia cuando es true. */
export const setMemberRole = async (
    companyId: string,
    userId: string,
    role: MemberRoleV2,
    options?: OverLimitOptions
): Promise<MemberOut> => {
    const body = { role, ...(options?.confirmOverLimit ? { confirm_over_limit: true } : {}) };
    const response = await api.put<MemberOut>(`/v2/companies/${companyId}/members/${userId}/role`, body);
    return response.data;
};

/** PUT /v2/companies/{companyId}/members/{userId}/rates. `is_gross` se omite si no se pasa (el backend conserva el valor). */
export const setMemberRates = async (
    companyId: string,
    userId: string,
    ratesConfig: Record<string, any>,
    isGross?: boolean
): Promise<MemberOut> => {
    const body: { rates_config: Record<string, any>; is_gross?: boolean } = { rates_config: ratesConfig };
    if (isGross !== undefined) body.is_gross = isGross;
    const response = await api.put<MemberOut>(`/v2/companies/${companyId}/members/${userId}/rates`, body);
    return response.data;
};

/** PUT /v2/companies/{companyId}/members/{userId}/settings. */
export const setMemberSettings = async (companyId: string, userId: string, settings: Record<string, any>): Promise<MemberOut> => {
    const response = await api.put<MemberOut>(`/v2/companies/${companyId}/members/${userId}/settings`, { settings });
    return response.data;
};

/** PUT /v2/companies/{companyId}/members/order. */
export const reorderMembers = async (companyId: string, userIds: string[]): Promise<{ message: string }> => {
    const response = await api.put<{ message: string }>(`/v2/companies/${companyId}/members/order`, { user_ids: userIds });
    return response.data;
};

/** GET /v2/companies/{companyId}/rates. */
export const listRates = async (companyId: string): Promise<MemberOut[]> => {
    const response = await api.get<MemberOut[]>(`/v2/companies/${companyId}/rates`);
    return response.data;
};
