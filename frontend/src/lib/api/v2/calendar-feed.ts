import api from "@/lib/api";

// Feed iCal de turnos por membresia (issue #128) contra `/api/v2/me/calendar-feed`.
// Las llamadas son silenciosas: el componente que las usa muestra su propio aviso.
// La URL del feed solo se devuelve al crear el token; el GET de estado no la incluye.

const SILENT = { meta: { silent: true } };

/** Estado del feed de la empresa activa. */
export interface CalendarFeedStatus {
    active: boolean;
    createdAt: string | null;
}

/** Resultado de crear o regenerar el token. `urlPath` es relativa al origen del portal. */
export interface CalendarFeedToken {
    token: string;
    urlPath: string;
    createdAt: string;
}

interface CalendarFeedStatusWire {
    active: boolean;
    created_at: string | null;
}

interface CalendarFeedTokenWire {
    token: string;
    url_path: string;
    created_at: string;
}

/** GET /v2/me/calendar-feed. Indica si hay un enlace activo para la empresa activa. */
export const getCalendarFeedStatus = async (): Promise<CalendarFeedStatus> => {
    const response = await api.get<CalendarFeedStatusWire>("/v2/me/calendar-feed", SILENT);
    return {
        active: response.data.active,
        createdAt: response.data.created_at,
    };
};

/** POST /v2/me/calendar-feed. Genera un token nuevo (regenerar invalida el anterior). */
export const createCalendarFeedToken = async (): Promise<CalendarFeedToken> => {
    const response = await api.post<CalendarFeedTokenWire>("/v2/me/calendar-feed", undefined, SILENT);
    return {
        token: response.data.token,
        urlPath: response.data.url_path,
        createdAt: response.data.created_at,
    };
};

/** DELETE /v2/me/calendar-feed. Revoca el enlace de la empresa activa. */
export const revokeCalendarFeedToken = async (): Promise<void> => {
    await api.delete("/v2/me/calendar-feed", SILENT);
};
