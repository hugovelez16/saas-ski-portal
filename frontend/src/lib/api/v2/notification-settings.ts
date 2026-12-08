import api from "@/lib/api";

// Configuracion de notificaciones por empresa (issue #97) contra `/api/v2/companies/{companyId}/notification-settings`.
// Los errores los muestra el componente (silent evita el toast duplicado); el 422 trae `detail` con las plantillas no validas.

export const NOTIFICATION_KINDS = ["work_log_assigned", "work_log_changed", "work_log_cancelled"] as const;

export type NotificationKind = (typeof NOTIFICATION_KINDS)[number];

export type NotificationMode = "automatico" | "manual";

export interface NotificationTemplate {
    title: string;
    body: string;
}

export interface NotificationSettings {
    mode: NotificationMode;
    email_fallback: boolean;
    templates: Record<NotificationKind, NotificationTemplate>;
    updated_at?: string;
}

/** Cuerpo de PUT: la respuesta trae ademas `updated_at`, que no se envia. */
export type NotificationSettingsBody = Omit<NotificationSettings, "updated_at">;

/** GET /v2/companies/{companyId}/notification-settings. Solo manager de la empresa. */
export const getNotificationSettings = async (companyId: string): Promise<NotificationSettings> => {
    const response = await api.get<NotificationSettings>(
        `/v2/companies/${companyId}/notification-settings`,
        { meta: { silent: true } },
    );
    return response.data;
};

/** PUT /v2/companies/{companyId}/notification-settings. Devuelve 422 si una plantilla usa variables no admitidas o importes. */
export const saveNotificationSettings = async (
    companyId: string,
    body: NotificationSettingsBody,
): Promise<NotificationSettings> => {
    const response = await api.put<NotificationSettings>(
        `/v2/companies/${companyId}/notification-settings`,
        body,
        { meta: { silent: true } },
    );
    return response.data;
};
