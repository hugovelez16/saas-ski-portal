import api from "@/lib/api";
import type { AppModule, ModuleSubscription } from "@/lib/types";
import { fromV2Module, fromV2Subscription } from "./adapters";

/** Módulo v2 (snake_case). */
export interface ModuleV2 {
    id: string;
    code_name: string;
    name: string;
    description: string | null;
    is_active: boolean;
    created_at: string;
    updated_at: string;
}

/** Suscripción v2 (snake_case). `module` y `company` vienen embebidos. */
export interface SubscriptionV2 {
    id: string;
    module_id: string;
    company_id: string;
    status: "active" | "trial" | "cancelled" | "expired";
    expires_at: string | null;
    notes: string | null;
    created_at: string;
    updated_at: string;
    module: ModuleV2 | null;
    company: { id: string; name: string; is_active?: boolean } | null;
}

/** GET /v2/modules. Las pantallas reciben `AppModule` camelCase. */
export const getModules = async (includeInactive = false): Promise<AppModule[]> => {
    const response = await api.get<ModuleV2[]>("/v2/modules", {
        params: { include_inactive: includeInactive }
    });
    return response.data.map(fromV2Module);
};

/** GET /v2/modules/me. */
export const getMyModules = async (companyId?: string): Promise<AppModule[]> => {
    const params = companyId ? { company_id: companyId } : undefined;
    const response = await api.get<ModuleV2[]>("/v2/modules/me", { params });
    return response.data.map(fromV2Module);
};

/** POST /v2/admin/modules. */
export const createModule = async (data: {
    codeName: string;
    name: string;
    description?: string;
    isActive?: boolean;
}): Promise<AppModule> => {
    const response = await api.post<ModuleV2>("/v2/admin/modules", {
        code_name: data.codeName,
        name: data.name,
        description: data.description,
        is_active: data.isActive,
    });
    return fromV2Module(response.data);
};

/** PUT /v2/admin/modules/{id}. */
export const updateModule = async (moduleId: string, data: {
    name?: string;
    description?: string;
    isActive?: boolean;
}): Promise<AppModule> => {
    const response = await api.put<ModuleV2>(`/v2/admin/modules/${moduleId}`, {
        name: data.name,
        description: data.description,
        is_active: data.isActive,
    });
    return fromV2Module(response.data);
};

/** GET /v2/admin/modules/{id}. */
export const getModule = async (moduleId: string): Promise<AppModule> => {
    const response = await api.get<ModuleV2>(`/v2/admin/modules/${moduleId}`);
    return fromV2Module(response.data);
};

/** GET /v2/modules/subscriptions. Envia company_id y module_id solo si vienen. */
export const getSubscriptions = async (params?: {
    companyId?: string;
    moduleId?: string;
}): Promise<ModuleSubscription[]> => {
    const queryParams: Record<string, string> = {};
    if (params?.companyId) queryParams.company_id = params.companyId;
    if (params?.moduleId) queryParams.module_id = params.moduleId;

    const response = await api.get<SubscriptionV2[]>("/v2/modules/subscriptions", { params: queryParams });
    return response.data.map(fromV2Subscription);
};

/** POST /v2/admin/modules/subscriptions. */
export const createSubscription = async (data: {
    moduleId: string;
    companyId: string;
    status?: string;
    expiresAt?: string;
    notes?: string;
}): Promise<ModuleSubscription> => {
    const response = await api.post<SubscriptionV2>("/v2/admin/modules/subscriptions", {
        module_id: data.moduleId,
        company_id: data.companyId,
        status: data.status,
        expires_at: data.expiresAt,
        notes: data.notes,
    });
    return fromV2Subscription(response.data);
};

/** PUT /v2/admin/modules/subscriptions/{id}. `expiresAt: null` se envia como `expires_at: null`. */
export const updateSubscription = async (subId: string, data: {
    status?: string;
    expiresAt?: string | null;
    notes?: string;
}): Promise<ModuleSubscription> => {
    const response = await api.put<SubscriptionV2>(`/v2/admin/modules/subscriptions/${subId}`, {
        status: data.status,
        expires_at: data.expiresAt,
        notes: data.notes,
    });
    return fromV2Subscription(response.data);
};
