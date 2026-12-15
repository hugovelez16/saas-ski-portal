import api from "@/lib/api";

// Solo platform admin. Contrato v2: el backend responde en snake_case; este cliente
// lo convierte a camelCase. Las claves de byKind (tipos de notificacion) se entregan tal cual.
// Las fechas de la query se envian como YYYY-MM-DD.

export interface NotificationKindStats {
    sent: number;
    failed: number;
}

export interface NotificationStats {
    companyId: string;
    from: string;
    to: string;
    sent: number;
    failed: number;
    discarded: number;
    pending: number;
    byKind: Record<string, NotificationKindStats>;
    subscriptions: {
        active: number;
        disabled: number;
    };
    membersWithActivePush: number;
    activeMembers: number;
}

export interface NotificationStatsParams {
    /** YYYY-MM-DD */
    from?: string;
    /** YYYY-MM-DD */
    to?: string;
}

/** Forma de la respuesta tal como llega del backend (snake_case). */
interface NotificationStatsWire {
    company_id: string;
    from: string;
    to: string;
    sent: number;
    failed: number;
    discarded: number;
    pending: number;
    by_kind: Record<string, NotificationKindStats>;
    subscriptions: {
        active: number;
        disabled: number;
    };
    members_with_active_push: number;
    active_members: number;
}

/** GET /v2/admin/companies/{companyId}/notification-stats (solo platform admin). */
export const getNotificationStats = async (
    companyId: string,
    params: NotificationStatsParams = {}
): Promise<NotificationStats> => {
    const query: Record<string, string> = {};

    if (params.from) query.from = params.from;
    if (params.to) query.to = params.to;

    const response = await api.get<NotificationStatsWire>(
        `/v2/admin/companies/${encodeURIComponent(companyId)}/notification-stats`,
        { params: query }
    );
    const data = response.data;
    return {
        companyId: data.company_id,
        from: data.from,
        to: data.to,
        sent: data.sent,
        failed: data.failed,
        discarded: data.discarded,
        pending: data.pending,
        byKind: data.by_kind,
        subscriptions: {
            active: data.subscriptions.active,
            disabled: data.subscriptions.disabled,
        },
        membersWithActivePush: data.members_with_active_push,
        activeMembers: data.active_members,
    };
};
