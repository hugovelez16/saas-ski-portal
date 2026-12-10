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

export type SupportReportType = "manual" | "error";
export type SupportReportStatus = "nuevo" | "resuelto";

export interface AdminSupportReportItem {
    id: string;
    userId: string;
    userEmail: string | null;
    companyId: string | null;
    companyName: string | null;
    type: SupportReportType;
    subject: string | null;
    description: string | null;
    url: string | null;
    technicalDetail: Record<string, unknown> | null;
    userAgent: string | null;
    status: SupportReportStatus;
    createdAt: string;
}

export interface AdminSupportReportPage {
    total: number;
    items: AdminSupportReportItem[];
}

export interface AdminSupportReportParams {
    status?: SupportReportStatus | "";
    type?: SupportReportType | "";
    limit?: number;
    offset?: number;
}

interface AdminSupportReportItemWire {
    id: string;
    user_id: string;
    user_email: string | null;
    company_id: string | null;
    company_name: string | null;
    type: SupportReportType;
    subject: string | null;
    description: string | null;
    url: string | null;
    technical_detail: Record<string, unknown> | null;
    user_agent: string | null;
    status: SupportReportStatus;
    created_at: string;
}

interface AdminSupportReportPageWire {
    total: number;
    items: AdminSupportReportItemWire[];
}

const mapAdminSupportReportItem = (item: AdminSupportReportItemWire): AdminSupportReportItem => ({
    id: item.id,
    userId: item.user_id,
    userEmail: item.user_email,
    companyId: item.company_id,
    companyName: item.company_name,
    type: item.type,
    subject: item.subject,
    description: item.description,
    url: item.url,
    technicalDetail: item.technical_detail,
    userAgent: item.user_agent,
    status: item.status,
    createdAt: item.created_at,
});

/** GET /v2/admin/support-reports (solo platform admin). */
export const getAdminSupportReports = async (
    params: AdminSupportReportParams = {},
): Promise<AdminSupportReportPage> => {
    const query: Record<string, string | number> = {};

    if (params.status) query.status = params.status;
    if (params.type) query.type = params.type;
    if (params.limit !== undefined) query.limit = params.limit;
    if (params.offset !== undefined) query.offset = params.offset;

    const response = await api.get<AdminSupportReportPageWire>("/v2/admin/support-reports", { params: query });
    return {
        total: response.data.total,
        items: response.data.items.map(mapAdminSupportReportItem),
    };
};

/** PATCH /v2/admin/support-reports/{reportId} (solo platform admin). */
export const updateSupportReportStatus = async (
    reportId: string,
    status: SupportReportStatus,
): Promise<AdminSupportReportItem> => {
    const response = await api.patch<AdminSupportReportItemWire>(`/v2/admin/support-reports/${reportId}`, {
        status,
    });
    return mapAdminSupportReportItem(response.data);
};
