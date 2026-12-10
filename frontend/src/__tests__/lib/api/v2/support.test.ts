import { describe, it, expect, vi, beforeEach } from "vitest";
import api from "@/lib/api";
import { getAdminSupportReports, updateSupportReportStatus } from "@/lib/api/v2/support";

vi.mock("@/lib/api", () => ({
    default: {
        get: vi.fn(),
        post: vi.fn(),
        patch: vi.fn(),
    },
}));

const mockedApi = vi.mocked(api);

const wireItem = {
    id: "rep-1",
    user_id: "u-1",
    user_email: "monitor@vesotel.com",
    company_id: "c-1",
    company_name: "Escuela Sierra",
    type: "error",
    subject: "Error 500",
    description: "Fallo al guardar el parte",
    url: "/manager/shifts",
    technical_detail: { endpoint: "/v2/work-logs", method: "POST", status: 500, request_id: "req-1" },
    user_agent: "Mozilla/5.0",
    status: "nuevo",
    created_at: "2026-04-01T10:00:00Z",
};

describe("Support admin API Client (v2)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it("getAdminSupportReports envia filtros en snake_case y conserva offset 0", async () => {
        (mockedApi.get as ReturnType<typeof vi.fn>).mockResolvedValue({ data: { total: 0, items: [] } });

        await getAdminSupportReports({ status: "nuevo", type: "error", limit: 50, offset: 0 });

        expect(mockedApi.get).toHaveBeenCalledWith("/v2/admin/support-reports", {
            params: { status: "nuevo", type: "error", limit: 50, offset: 0 },
        });
    });

    it("getAdminSupportReports omite filtros vacios y mapea camelCase", async () => {
        (mockedApi.get as ReturnType<typeof vi.fn>).mockResolvedValue({ data: { total: 1, items: [wireItem] } });

        const result = await getAdminSupportReports({ status: "", type: undefined });

        expect(mockedApi.get).toHaveBeenCalledWith("/v2/admin/support-reports", { params: {} });
        expect(result).toEqual({
            total: 1,
            items: [
                {
                    id: "rep-1",
                    userId: "u-1",
                    userEmail: "monitor@vesotel.com",
                    companyId: "c-1",
                    companyName: "Escuela Sierra",
                    type: "error",
                    subject: "Error 500",
                    description: "Fallo al guardar el parte",
                    url: "/manager/shifts",
                    technicalDetail: {
                        endpoint: "/v2/work-logs",
                        method: "POST",
                        status: 500,
                        request_id: "req-1",
                    },
                    userAgent: "Mozilla/5.0",
                    status: "nuevo",
                    createdAt: "2026-04-01T10:00:00Z",
                },
            ],
        });
    });

    it("updateSupportReportStatus hace PATCH /v2/admin/support-reports/{id} y mapea la respuesta", async () => {
        const resolvedWire = { ...wireItem, status: "resuelto" };
        (mockedApi.patch as ReturnType<typeof vi.fn>).mockResolvedValue({ data: resolvedWire });

        const result = await updateSupportReportStatus("rep-1", "resuelto");

        expect(mockedApi.patch).toHaveBeenCalledWith("/v2/admin/support-reports/rep-1", { status: "resuelto" });
        expect(result.status).toBe("resuelto");
        expect(result.companyName).toBe("Escuela Sierra");
    });
});
