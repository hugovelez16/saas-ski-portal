import api, { describeLoadError } from "@/lib/api";

// Cliente de Web Push (issue #96, F1) contra `/api/v2/push/*`, y difusiones del manager (issue #98, F3).
// Las llamadas son silenciosas: el componente que las usa muestra su propio aviso.

const SILENT = { meta: { silent: true } };

/** Error de difusion por limite de envios por empresa y hora (HTTP 429). */
export class BroadcastRateLimitError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "BroadcastRateLimitError";
  }
}

/** Destinatarios de una difusion: todo el equipo o lista de `user_id` de miembros activos. */
export type BroadcastRecipients = "all" | string[];

/** Cuerpo de POST /v2/companies/{companyId}/notifications/broadcast. `url` es opcional (ruta relativa). */
export interface BroadcastRequest {
  recipients: BroadcastRecipients;
  title: string;
  body: string;
  url?: string;
}

/** Respuesta 202 de la difusion: numero de avisos encolados (uno por destinatario). */
export interface BroadcastResult {
  eventCount: number;
}

/**
 * POST /v2/companies/{companyId}/notifications/broadcast. Solo manager de la empresa y PA.
 * Un 429 se lanza como `BroadcastRateLimitError`; el resto de errores pasan tal cual.
 */
export const sendBroadcast = async (companyId: string, data: BroadcastRequest): Promise<BroadcastResult> => {
  try {
    const response = await api.post<{ event_count: number }>(
      `/v2/companies/${companyId}/notifications/broadcast`,
      data,
      SILENT,
    );
    return { eventCount: response.data.event_count };
  } catch (error) {
    if ((error as { response?: { status?: number } })?.response?.status === 429) {
      throw new BroadcastRateLimitError(describeLoadError(error, "Limite de difusiones alcanzado."));
    }
    throw error;
  }
};

/** Suscripcion de un dispositivo, en camelCase (el backend responde en snake_case). */
export interface PushSubscriptionItem {
    id: string;
    userAgent: string | null;
    createdAt: string;
    lastSuccessAt: string | null;
    disabledAt: string | null;
}

interface PushSubscriptionWire {
    id: string;
    user_agent: string | null;
    created_at: string;
    last_success_at: string | null;
    disabled_at: string | null;
}

/** Resultado de POST /v2/push/test. */
export interface PushTestResult {
    sent: number;
    failed: number;
}

/** GET /v2/push/vapid-public-key. Devuelve la clave publica VAPID en base64url. */
export const getVapidPublicKey = async (): Promise<string> => {
    const response = await api.get<{ public_key: string }>("/v2/push/vapid-public-key", SILENT);
    return response.data.public_key;
};

/** POST /v2/push/subscriptions. Registra el endpoint y las claves del dispositivo. */
export const subscribePush = async (data: {
    endpoint: string;
    p256dh: string;
    auth: string;
}): Promise<{ id: string }> => {
    const response = await api.post<{ id: string }>("/v2/push/subscriptions", data, SILENT);
    return { id: response.data.id };
};

/** GET /v2/push/subscriptions. Dispositivos suscritos del usuario actual. */
export const listPushSubscriptions = async (): Promise<PushSubscriptionItem[]> => {
    const response = await api.get<PushSubscriptionWire[]>("/v2/push/subscriptions", SILENT);
    return response.data.map((item) => ({
        id: item.id,
        userAgent: item.user_agent,
        createdAt: item.created_at,
        lastSuccessAt: item.last_success_at,
        disabledAt: item.disabled_at,
    }));
};

/** DELETE /v2/push/subscriptions/:id. Da de baja un dispositivo. */
export const deletePushSubscription = async (id: string): Promise<void> => {
    await api.delete(`/v2/push/subscriptions/${id}`, SILENT);
};

/** POST /v2/push/test. Envia una notificacion de prueba a los dispositivos del usuario. */
export const sendTestPush = async (): Promise<PushTestResult> => {
    const response = await api.post<PushTestResult>("/v2/push/test", undefined, SILENT);
    return response.data;
};

/** Horas de silencio: inicio y fin en `HH:MM` dentro de la zona horaria indicada (IANA). */
export interface QuietHours {
    start: string;
    end: string;
    timezone: string;
}

/** Preferencias de push del usuario en una empresa (issue #99), en camelCase. */
export interface PushPreferences {
    pushEnabled: boolean;
    pushWorkLogs: boolean;
    pushBroadcasts: boolean;
    quietHours: QuietHours | null;
    consentAt: string | null;
    consentRevokedAt: string | null;
}

/** Campos que se envian al guardar. El backend fija `consent_at` y `consent_revoked_at`. */
export type PushPreferencesInput = Pick<
    PushPreferences,
    "pushEnabled" | "pushWorkLogs" | "pushBroadcasts" | "quietHours"
>;

interface PushPreferencesWire {
    push_enabled: boolean;
    push_work_logs: boolean;
    push_broadcasts: boolean;
    quiet_hours: QuietHours | null;
    consent_at: string | null;
    consent_revoked_at: string | null;
}

const pushPreferencesUrl = (companyId: string) => `/v2/companies/${companyId}/push-preferences/me`;

function preferenciasDesdeWire(item: PushPreferencesWire): PushPreferences {
    return {
        pushEnabled: item.push_enabled,
        pushWorkLogs: item.push_work_logs,
        pushBroadcasts: item.push_broadcasts,
        quietHours: item.quiet_hours ?? null,
        consentAt: item.consent_at ?? null,
        consentRevokedAt: item.consent_revoked_at ?? null,
    };
}

/** GET /v2/companies/{companyId}/push-preferences/me. Sin fila en el backend devuelve los valores por defecto. */
export const getPushPreferences = async (companyId: string): Promise<PushPreferences> => {
    const response = await api.get<PushPreferencesWire>(pushPreferencesUrl(companyId), SILENT);
    return preferenciasDesdeWire(response.data);
};

/** PUT /v2/companies/{companyId}/push-preferences/me. Devuelve las preferencias guardadas. */
export const savePushPreferences = async (
    companyId: string,
    prefs: PushPreferencesInput,
): Promise<PushPreferences> => {
    const response = await api.put<PushPreferencesWire>(
        pushPreferencesUrl(companyId),
        {
            push_enabled: prefs.pushEnabled,
            push_work_logs: prefs.pushWorkLogs,
            push_broadcasts: prefs.pushBroadcasts,
            quiet_hours: prefs.quietHours,
        },
        SILENT,
    );
    return preferenciasDesdeWire(response.data);
};
