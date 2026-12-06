import api from "@/lib/api";
import type { SupportErrorDetail } from "@/lib/api";

/** Cuerpo de POST /v2/support/reports. */
export type SupportReportCreate = {
    type: "manual" | "error";
    subject?: string;
    description?: string;
    url?: string;
    technical_detail?: SupportErrorDetail;
};

/** POST /v2/support/reports. No notifica errores (silent): lo gestiona el dialogo. */
export const createSupportReport = async (
    body: SupportReportCreate,
    config?: { meta?: { silent?: boolean } },
): Promise<{ id: string }> => {
    const response = await api.post<{ id: string }>("/v2/support/reports", body, {
        meta: { silent: true },
        ...config,
    });
    return response.data;
};
