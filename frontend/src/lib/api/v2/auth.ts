import api from "@/lib/api";

export interface TokenV2 {
    access_token: string;
    token_type: string;
    requires_2fa?: boolean;
}

export interface TwoFactorSetupV2 {
    secret: string;
    qr_code_uri: string;
}

export interface SessionV2 {
    id: string;
    device_name: string | null;
    ip_address: string | null;
    is_active: boolean;
    last_active: string;
    created_at: string;
}

export interface ResetPasswordV2 {
    token: string;
    new_password: string;
}

export interface SwitchScopeV2 {
    company_id: string | null;
    view_as?: "manager" | "worker";
}

export const devLoginV2 = async (options?: { silent?: boolean }): Promise<TokenV2> => {
    const response = options?.silent
        ? await api.post<TokenV2>("/v2/auth/dev-login", undefined, { meta: { silent: true } })
        : await api.post<TokenV2>("/v2/auth/dev-login");
    return response.data;
};

export const loginWithPasswordV2 = async (formData: URLSearchParams): Promise<TokenV2> => {
    const response = await api.post<TokenV2>("/v2/auth/token", formData, {
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
    });
    return response.data;
};

export const verify2faV2 = async (body: { code: string; company_id?: string }): Promise<TokenV2> => {
    const response = await api.post<TokenV2>("/v2/auth/verify-2fa", body);
    return response.data;
};

export const refreshTokenV2 = async (): Promise<{ access_token: string; token_type: string }> => {
    const response = await api.post("/v2/auth/refresh-token");
    return response.data;
};

export const logoutV2 = async (): Promise<void> => {
    await api.post("/v2/auth/logout");
};

export const setup2faV2 = async (): Promise<TwoFactorSetupV2> => {
    const response = await api.post<TwoFactorSetupV2>("/v2/auth/2fa/setup");
    return response.data;
};

export const activate2faV2 = async (code: string): Promise<{ message: string }> => {
    const response = await api.post<{ message: string }>("/v2/auth/2fa/activate", { code });
    return response.data;
};

export const disable2faV2 = async (code: string): Promise<{ message: string }> => {
    const response = await api.post<{ message: string }>("/v2/auth/2fa/disable", { code });
    return response.data;
};

export const listSessionsV2 = async (): Promise<SessionV2[]> => {
    const response = await api.get<SessionV2[]>("/v2/auth/sessions");
    return response.data;
};

export const revokeSessionV2 = async (sessionId: string): Promise<{ message: string }> => {
    const response = await api.delete<{ message: string }>(`/v2/auth/sessions/${sessionId}`);
    return response.data;
};

export const forgotPasswordV2 = async (email: string): Promise<{ message: string }> => {
    const response = await api.post<{ message: string }>("/v2/auth/forgot-password", { email });
    return response.data;
};

export const resetPasswordV2 = async (data: ResetPasswordV2): Promise<{ message: string }> => {
    const response = await api.post<{ message: string }>("/v2/auth/reset-password", data);
    return response.data;
};

export const switchScopeV2 = async (body: SwitchScopeV2): Promise<TokenV2> => {
    const response = await api.post<TokenV2>("/v2/auth/switch-scope", body);
    return response.data;
};

export const stopImpersonationV2 = async (): Promise<{ message: string }> => {
    const response = await api.post<{ message: string }>("/v2/auth/stop-impersonation");
    return response.data;
};

export interface RegisterV2 {
    email: string;
    password: string;
    first_name: string;
    last_name: string;
}

export const registerV2 = async (body: RegisterV2): Promise<{ message: string }> => {
    const response = await api.post<{ message: string }>("/v2/auth/register", body);
    return response.data;
};

export const verifyEmailV2 = async (token: string): Promise<{ message: string }> => {
    const response = await api.post<{ message: string }>("/v2/auth/verify-email", { token });
    return response.data;
};

export const resendVerificationV2 = async (email: string): Promise<{ message: string }> => {
    const response = await api.post<{ message: string }>("/v2/auth/resend-verification", { email });
    return response.data;
};

// Navegacion de pagina completa hacia el inicio de sesion con Google (no es una llamada axios).
export const googleSignInUrl = (next?: string): string =>
    "/api/v2/auth/google/start" + (next ? "?next=" + encodeURIComponent(next) : "");
