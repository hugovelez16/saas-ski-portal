import api from "@/lib/api";

// Solo platform admin. Contrato v2: el backend responde en snake_case; este cliente
// lo convierte a camelCase en los campos de primer nivel. Las claves internas de
// old_value, new_value y extra_data se entregan tal cual.
// La query se envia en snake_case.

export interface AuditLogItem {
    id: string;
    action: string;
    createdAt: string;
    actorUserId: string | null;
    actorEmail: string | null;
    companyId: string | null;
    targetUserId: string | null;
    targetEmail: string | null;
    oldValue: Record<string, unknown> | null;
    newValue: Record<string, unknown> | null;
    reason: string | null;
    extraData: Record<string, unknown> | null;
}

export interface AuditLogPage {
    total: number;
    items: AuditLogItem[];
}

export interface AuditLogParams {
    companyId?: string;
    actorUserId?: string;
    targetUserId?: string;
    action?: string;
    /** ISO 8601 datetime (con zona horaria). */
    from?: string;
    /** ISO 8601 datetime (con zona horaria). */
    to?: string;
    /** Rango 1..200. Por defecto 50 en backend. */
    limit?: number;
    offset?: number;
}

export interface AuditLogPurgePreview {
    before: string;
    count: number;
}

export interface AuditLogPurgeRequest {
    before: string;
    reason?: string;
}

export interface AuditLogPurgeResponse {
    before: string;
    deletedCount: number;
    auditLogId: string;
}

/** Forma de un registro tal como llega del backend (snake_case en el primer nivel). */
interface AuditLogItemWire {
    id: string;
    action: string;
    created_at: string;
    actor_user_id: string | null;
    actor_email: string | null;
    company_id: string | null;
    target_user_id: string | null;
    target_email: string | null;
    old_value: Record<string, unknown> | null;
    new_value: Record<string, unknown> | null;
    reason: string | null;
    extra_data: Record<string, unknown> | null;
}

interface AuditLogPageWire {
    total: number;
    items: AuditLogItemWire[];
}

interface AuditLogPurgeResponseWire {
    before: string;
    deleted_count: number;
    audit_log_id: string;
}

const mapItem = (item: AuditLogItemWire): AuditLogItem => ({
    id: item.id,
    action: item.action,
    createdAt: item.created_at,
    actorUserId: item.actor_user_id,
    actorEmail: item.actor_email,
    companyId: item.company_id,
    targetUserId: item.target_user_id,
    targetEmail: item.target_email,
    oldValue: item.old_value,
    newValue: item.new_value,
    reason: item.reason,
    extraData: item.extra_data,
});

/** GET /v2/admin/audit-logs (solo platform admin). */
export const getAuditLogs = async (params: AuditLogParams = {}): Promise<AuditLogPage> => {
    const query: Record<string, string | number> = {};

    if (params.companyId) query.company_id = params.companyId;
    if (params.actorUserId) query.actor_user_id = params.actorUserId;
    if (params.targetUserId) query.target_user_id = params.targetUserId;
    if (params.action) query.action = params.action;
    if (params.from) query.from = params.from;
    if (params.to) query.to = params.to;
    if (params.limit !== undefined) query.limit = params.limit;
    if (params.offset !== undefined) query.offset = params.offset;

    const response = await api.get<AuditLogPageWire>("/v2/admin/audit-logs", { params: query });
    return {
        total: response.data.total,
        items: response.data.items.map(mapItem),
    };
};

/** GET /v2/admin/audit-logs/actions (solo platform admin). */
export const getAuditActions = async (): Promise<string[]> => {
    const response = await api.get<string[]>("/v2/admin/audit-logs/actions");
    return response.data;
};

/** GET /v2/admin/audit-logs/purge-preview?before= (solo platform admin). */
export const getAuditPurgePreview = async (before: string): Promise<AuditLogPurgePreview> => {
    const response = await api.get<AuditLogPurgePreview>("/v2/admin/audit-logs/purge-preview", {
        params: { before },
    });
    return response.data;
};

/** POST /v2/admin/audit-logs/purge (solo platform admin). */
export const purgeAuditLogs = async (data: AuditLogPurgeRequest): Promise<AuditLogPurgeResponse> => {
    const body: AuditLogPurgeRequest = { before: data.before, reason: data.reason };
    const response = await api.post<AuditLogPurgeResponseWire>("/v2/admin/audit-logs/purge", body);
    return {
        before: response.data.before,
        deletedCount: response.data.deleted_count,
        auditLogId: response.data.audit_log_id,
    };
};
