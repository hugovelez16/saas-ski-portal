import api from "@/lib/api";

// Cliente de Web Push (issue #96, F1) contra `/api/v2/push/*`.
// Las llamadas son silenciosas: el componente que las usa muestra su propio aviso.

const SILENT = { meta: { silent: true } };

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
