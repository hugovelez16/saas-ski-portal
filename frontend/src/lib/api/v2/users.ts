import api from "@/lib/api";
import type { TokenV2 } from "@/lib/api/v2/auth";

/** Usuario v2 (snake_case). */
export interface UserV2 {
    id: string;
    email: string;
    first_name: string | null;
    last_name: string | null;
    role: string;
    is_active: boolean;
    is_manager?: boolean;
    is_active_worker?: boolean;
    must_change_password?: boolean;
    has_password?: boolean;
    is_2fa_enabled?: boolean;
    is_impersonated?: boolean;
    is_platform_admin?: boolean;
    active_company_id?: string | null;
    active_role?: string | null;
    is_read_only_view?: boolean;
    created_at: string;
}

export interface UserCreateV2 {
    email: string;
    first_name: string;
    last_name: string;
    company_id?: string | null;
    send_email?: boolean;
    /** Solo se envia cuando es true (confirmacion del cargo extra por plan). */
    confirm_over_limit?: boolean;
}

export interface UserUpdateV2 {
    first_name?: string | null;
    last_name?: string | null;
    email?: string;
    role?: "user";
    is_active?: boolean;
}

export interface MeUpdateV2 {
    first_name?: string | null;
    last_name?: string | null;
}

export interface ChangePasswordV2 {
    current_password: string;
    new_password: string;
}

/** GET /v2/me. */
export const getMe = async (config?: { meta?: { silent?: boolean } }): Promise<UserV2> => {
    const response = config ? await api.get<UserV2>("/v2/me", config) : await api.get<UserV2>("/v2/me");
    return response.data;
};

/** PUT /v2/me. */
export const updateMe = async (body: MeUpdateV2): Promise<UserV2> => {
    const response = await api.put<UserV2>("/v2/me", body);
    return response.data;
};

/** POST /v2/me/change-password. */
export const changePassword = async (body: ChangePasswordV2): Promise<void> => {
    await api.post("/v2/me/change-password", body);
};

/** POST /v2/me/password-setup-email. */
export const requestPasswordSetupEmail = async (): Promise<{ message: string }> => {
    const response = await api.post<{ message: string }>("/v2/me/password-setup-email");
    return response.data;
};

/** GET /v2/users/{userId} (platform admin y manager). */
export const getUser = async (userId: string): Promise<UserV2> => {
    const response = await api.get<UserV2>(`/v2/users/${userId}`);
    return response.data;
};

/** GET /v2/admin/users. */
export const listUsers = async (): Promise<UserV2[]> => {
    const response = await api.get<UserV2[]>("/v2/admin/users");
    return response.data;
};

/** POST /v2/admin/users. */
export const createUser = async (body: UserCreateV2): Promise<UserV2> => {
    const response = await api.post<UserV2>("/v2/admin/users", body);
    return response.data;
};

/** PUT /v2/admin/users/{userId}. */
export const updateUser = async (userId: string, body: UserUpdateV2): Promise<UserV2> => {
    const response = await api.put<UserV2>(`/v2/admin/users/${userId}`, body);
    return response.data;
};

/** PUT /v2/admin/users/{userId}/status?is_active=X. */
export const updateUserStatus = async (userId: string, isActive: boolean): Promise<any> => {
    const response = await api.put(`/v2/admin/users/${userId}/status`, null, { params: { is_active: isActive } });
    return response.data;
};

/** POST /v2/admin/users/{userId}/reset-password-email. */
export const resetPasswordEmail = async (userId: string): Promise<any> => {
    const response = await api.post(`/v2/admin/users/${userId}/reset-password-email`);
    return response.data;
};

/** POST /v2/admin/users/{userId}/reset-2fa. */
export const resetUser2fa = async (userId: string): Promise<{ message: string }> => {
    const response = await api.post(`/v2/admin/users/${userId}/reset-2fa`);
    return response.data;
};

/** POST /v2/admin/impersonate/{userId}. */
export const impersonateUser = async (userId: string): Promise<TokenV2> => {
    const response = await api.post<TokenV2>(`/v2/admin/impersonate/${userId}`);
    return response.data;
};

/** Sesion de un usuario (snake_case). */
export interface UserSessionV2 {
    id: string;
    device_name: string | null;
    ip_address: string | null;
    is_active: boolean;
    revoked_at: string | null;
    last_active: string;
    created_at: string;
}

/**
 * GET /v2/admin/users/{userId}/sessions. Sin toast global: la tarjeta pinta el error en linea.
 */
export const listUserSessions = async (userId: string): Promise<UserSessionV2[]> => {
    const response = await api.get<UserSessionV2[]>(`/v2/admin/users/${userId}/sessions`, { meta: { silent: true } });
    return response.data;
};

/** DELETE /v2/admin/users/{userId}/sessions/{sessionId}. Sin toast global (error en linea). */
export const revokeUserSession = async (userId: string, sessionId: string): Promise<{ message: string }> => {
    const response = await api.delete<{ message: string }>(`/v2/admin/users/${userId}/sessions/${sessionId}`, { meta: { silent: true } });
    return response.data;
};

/** DELETE /v2/admin/users/{userId}/sessions. Sin toast global (error en linea). */
export const revokeAllUserSessions = async (userId: string): Promise<{ message: string; revoked_count: number }> => {
    const response = await api.delete<{ message: string; revoked_count: number }>(`/v2/admin/users/${userId}/sessions`, { meta: { silent: true } });
    return response.data;
};
