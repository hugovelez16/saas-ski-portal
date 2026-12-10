import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const { getAdminSupportReports, updateSupportReportStatus, replace, auth, toast } = vi.hoisted(() => ({
    getAdminSupportReports: vi.fn(),
    updateSupportReportStatus: vi.fn(),
    replace: vi.fn(),
    auth: { user: null as { id: string; role?: string; isPlatformAdmin?: boolean } | null, loading: false },
    toast: vi.fn(),
}));

vi.mock("@/lib/api/v2/support", () => ({
    getAdminSupportReports,
    updateSupportReportStatus,
}));

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({ user: auth.user, loading: auth.loading }),
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast }),
}));

vi.mock("next/navigation", () => ({
    useRouter: () => ({ push: vi.fn(), replace }),
}));

import AdminSupportReportsPage from "@/app/(app)/admin/support-reports/page";

class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

function buildItem(overrides: Record<string, unknown> = {}) {
    return {
        id: "rep-1",
        userId: "u-1",
        userEmail: "monitor@vesotel.com",
        companyId: "c-1",
        companyName: "Escuela Sierra",
        type: "error",
        subject: "Error en partes",
        description: "No se pudo guardar el turno de la tarde.",
        url: "/manager/shifts",
        technicalDetail: { endpoint: "/v2/work-logs", method: "POST", status: 500, request_id: "req-123" },
        userAgent: "Mozilla/5.0 Test",
        status: "nuevo",
        createdAt: "2026-04-01T10:00:00Z",
        ...overrides,
    };
}

function renderPage() {
    const client = new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    return render(
        <QueryClientProvider client={client}>
            <AdminSupportReportsPage />
        </QueryClientProvider>
    );
}

describe("AdminSupportReportsPage (admin/support-reports, R-AUD-06, R-ACC-25, ADR-0005)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        auth.user = { id: crypto.randomUUID(), role: "admin", isPlatformAdmin: true };
        auth.loading = false;
        getAdminSupportReports.mockResolvedValue({ total: 1, items: [buildItem()] });
        updateSupportReportStatus.mockResolvedValue(buildItem({ status: "resuelto" }));
    });

    it("renderiza el listado con autor, empresa, tipo, estado y asunto", async () => {
        renderPage();

        expect(await screen.findByText("monitor@vesotel.com")).toBeInTheDocument();
        expect(screen.getByText("Escuela Sierra")).toBeInTheDocument();
        expect(screen.getByText("Error en partes")).toBeInTheDocument();
        expect(screen.getByText("Error")).toBeInTheDocument();
        expect(screen.getByText("Nuevo")).toBeInTheDocument();
        expect(screen.getByText("Mostrando 1-1 de 1")).toBeInTheDocument();
    });

    it("consulta con limit 50 y offset 0 al cargar", async () => {
        renderPage();

        await screen.findByText("monitor@vesotel.com");
        expect(getAdminSupportReports).toHaveBeenCalledWith(expect.objectContaining({ limit: 50, offset: 0 }));
    });

    it("muestra asunto, descripcion, URL, technical_detail, user_agent, autor y empresa al desplegar el detalle", async () => {
        renderPage();

        await screen.findByText("monitor@vesotel.com");
        fireEvent.click(screen.getByRole("button", { name: /ver/i }));

        expect(screen.getByText("No se pudo guardar el turno de la tarde.")).toBeInTheDocument();
        expect(screen.getByText("/manager/shifts")).toBeInTheDocument();
        expect(screen.getByText("Mozilla/5.0 Test")).toBeInTheDocument();
        expect(screen.getByText(/"request_id": "req-123"/)).toBeInTheDocument();
    });

    it("marca un reporte nuevo como resuelto y refresca la tabla", async () => {
        renderPage();
        await screen.findByText("monitor@vesotel.com");

        fireEvent.click(screen.getByRole("button", { name: /marcar resuelto/i }));
        await waitFor(() => expect(updateSupportReportStatus).toHaveBeenCalledWith("rep-1", "resuelto"));
        await waitFor(() => expect(getAdminSupportReports).toHaveBeenCalledTimes(2));
    });

    it("reabre un reporte resuelto a nuevo y refresca la tabla", async () => {
        getAdminSupportReports.mockResolvedValue({
            total: 1,
            items: [buildItem({ status: "resuelto" })],
        });
        updateSupportReportStatus.mockResolvedValue(buildItem({ status: "nuevo" }));

        renderPage();
        const reopenButton = await screen.findByRole("button", { name: /reabrir/i });
        fireEvent.click(reopenButton);

        await waitFor(() => expect(updateSupportReportStatus).toHaveBeenCalledWith("rep-1", "nuevo"));
        await waitFor(() => expect(getAdminSupportReports).toHaveBeenCalledTimes(2));
    });

    it("pagina hacia delante con offset 50 cuando hay mas reportes", async () => {
        getAdminSupportReports.mockResolvedValue({ total: 120, items: [buildItem()] });
        renderPage();

        await screen.findByText("Mostrando 1-1 de 120");
        fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));

        await waitFor(() =>
            expect(getAdminSupportReports).toHaveBeenLastCalledWith(expect.objectContaining({ offset: 50, limit: 50 }))
        );
    });

    it("redirige a /dashboard y no consulta si el usuario no es platform admin (R-AUD-06, R-ACC-25, ADR-0005)", async () => {
        auth.user = { id: crypto.randomUUID(), role: "manager", isPlatformAdmin: false };
        renderPage();

        await waitFor(() => expect(replace).toHaveBeenCalledWith("/dashboard"));
        expect(getAdminSupportReports).not.toHaveBeenCalled();
    });
});
