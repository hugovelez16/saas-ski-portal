import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Pagina nueva: frontend/src/app/(app)/admin/notifications/page.tsx.
// Contrato supuesto: cliente frontend/src/lib/api/v2/notification-stats.ts con
// getNotificationStats(companyId, { from?, to? }) y la forma NotificationStats
// (camelCase). La empresa por defecto es la primera de getCompaniesDetailed.
// Cada contador lleva su etiqueta y su valor en el mismo elemento padre.

const { getNotificationStats, getCompaniesDetailed, auth } = vi.hoisted(() => ({
    getNotificationStats: vi.fn(),
    getCompaniesDetailed: vi.fn(),
    auth: { user: null as any, loading: false },
}));

vi.mock("@/lib/api/v2/notification-stats", () => ({
    getNotificationStats,
}));

vi.mock("@/lib/api/companies", () => ({
    getCompaniesDetailed,
}));

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({ user: auth.user, loading: auth.loading }),
}));

vi.mock("next/navigation", () => ({
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

import NotificationStatsPage from "@/app/(app)/admin/notifications/page";

// jsdom no implementa ResizeObserver, que usan los componentes Radix (Select).
class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

function buildStats(overrides: Record<string, unknown> = {}) {
    return {
        companyId: "c-1",
        from: "2026-01-01T00:00:00Z",
        to: "2026-01-31T23:59:59Z",
        sent: 8,
        failed: 2,
        discarded: 1,
        pending: 4,
        byKind: {
            reserva: { sent: 5, failed: 1 },
            recordatorio: { sent: 3, failed: 1 },
        },
        subscriptions: { active: 12, disabled: 3 },
        membersWithActivePush: 3,
        activeMembers: 10,
        ...overrides,
    };
}

function renderPage() {
    const client = new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    return render(
        <QueryClientProvider client={client}>
            <NotificationStatsPage />
        </QueryClientProvider>
    );
}

describe("NotificationStatsPage (admin/notifications)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        auth.user = { id: "u-1", role: "admin", isPlatformAdmin: true };
        auth.loading = false;
        getCompaniesDetailed.mockResolvedValue([{ id: "c-1", name: "Escuela Sierra" }]);
        getNotificationStats.mockResolvedValue(buildStats());
    });

    // (a) #100: muestra contadores y suscripciones
    it("muestra los contadores enviados, fallidos, descartados, pendientes y suscripciones", async () => {
        renderPage();

        expect(await screen.findByText("Enviadas")).toBeInTheDocument();
        expect(screen.getByText("Enviadas").parentElement).toHaveTextContent("8");
        expect(screen.getByText("Fallidas").parentElement).toHaveTextContent("2");
        expect(screen.getByText("Descartadas").parentElement).toHaveTextContent("1");
        expect(screen.getByText("Pendientes").parentElement).toHaveTextContent("4");
        expect(screen.getByText("Suscripciones activas").parentElement).toHaveTextContent("12");
        expect(screen.getByText("Suscripciones deshabilitadas").parentElement).toHaveTextContent("3");
    });

    // (b) #100: tasa de entrega = sent / (sent + failed)
    it("muestra la tasa de entrega en porcentaje: 8 enviadas y 2 fallidas dan 80%", async () => {
        renderPage();

        expect(await screen.findByText("80%")).toBeInTheDocument();
    });

    // (b-bis) Decision: sin envios ni fallos la tasa muestra "Sin datos" (no "0%" ni "NaN%").
    // Se usa pending > 0 para que la pagina no entre en el estado vacio (d).
    it("muestra 'Sin datos' como tasa cuando sent + failed es 0", async () => {
        getNotificationStats.mockResolvedValue(
            buildStats({ sent: 0, failed: 0, discarded: 0, pending: 1, byKind: {} })
        );
        renderPage();

        expect(await screen.findByText("Sin datos")).toBeInTheDocument();
        expect(screen.queryByText(/NaN/)).not.toBeInTheDocument();
        expect(screen.queryByText("0%")).not.toBeInTheDocument();
    });

    // (c) cambiar el rango vuelve a consultar con from/to nuevos
    it("cambiar el rango de fechas vuelve a llamar a getNotificationStats con from y to nuevos", async () => {
        renderPage();
        await screen.findByText("Enviadas");

        fireEvent.change(screen.getByLabelText(/desde/i), { target: { value: "2026-02-01" } });
        fireEvent.change(screen.getByLabelText(/hasta/i), { target: { value: "2026-02-28" } });

        await waitFor(() =>
            expect(getNotificationStats).toHaveBeenLastCalledWith(
                "c-1",
                expect.objectContaining({
                    from: expect.stringContaining("2026-02-01"),
                    to: expect.stringContaining("2026-02-28"),
                })
            )
        );
    });

    // (d) estado vacio cuando todos los contadores son 0
    it("muestra el estado vacio cuando todos los contadores son 0", async () => {
        getNotificationStats.mockResolvedValue(
            buildStats({
                sent: 0,
                failed: 0,
                discarded: 0,
                pending: 0,
                byKind: {},
                subscriptions: { active: 0, disabled: 0 },
            })
        );
        renderPage();

        expect(await screen.findByText("Sin notificaciones en el periodo")).toBeInTheDocument();
    });

    // (e) estado de error cuando la llamada rechaza
    it("muestra el estado de error cuando la carga de contadores falla", async () => {
        getNotificationStats.mockRejectedValue(new Error("Network error"));
        renderPage();

        expect(await screen.findByText("No se pudieron cargar los contadores")).toBeInTheDocument();
    });

    // (f) desglose por kind
    it("muestra el desglose por tipo de notificacion (kind)", async () => {
        renderPage();

        expect(await screen.findByText("reserva")).toBeInTheDocument();
        expect(screen.getByText("recordatorio")).toBeInTheDocument();
        const reservaRow = screen.getByText("reserva").closest("tr") ?? screen.getByText("reserva").parentElement;
        expect(reservaRow).toHaveTextContent("5");
        expect(reservaRow).toHaveTextContent("1");
    });

    // R-458 (contador de miembros con avisos push): tarjeta "Miembros con avisos activos" con "X de Y".
    // X = membersWithActivePush, Y = activeMembers (contrato snake_case del backend mapeado a camelCase).
    it("muestra la tarjeta 'Miembros con avisos activos' con el valor 'X de Y'", async () => {
        renderPage();

        expect(await screen.findByText("Miembros con avisos activos")).toBeInTheDocument();
        expect(screen.getByText("Miembros con avisos activos").parentElement).toHaveTextContent("3 de 10");
    });

    // R-458: sin miembros con avisos activos la tarjeta muestra "0 de Y", no oculta el contador.
    it("muestra '0 de 5' cuando ningun miembro tiene avisos activos y hay 5 activos", async () => {
        getNotificationStats.mockResolvedValue(
            buildStats({ membersWithActivePush: 0, activeMembers: 5 })
        );
        renderPage();

        expect(await screen.findByText("Miembros con avisos activos")).toBeInTheDocument();
        expect(screen.getByText("Miembros con avisos activos").parentElement).toHaveTextContent("0 de 5");
    });

    // R-458: el texto de ayuda explica que se cuentan miembros (no dispositivos) con avisos activados,
    // distinto de "Suscripciones activas" que cuenta dispositivos.
    it("incluye un texto de ayuda que distingue miembros de dispositivos y menciona 'avisos activados'", async () => {
        renderPage();

        expect(await screen.findByText("Miembros con avisos activos")).toBeInTheDocument();
        const card = screen.getByText("Miembros con avisos activos").parentElement as HTMLElement;
        expect(card).toHaveTextContent(/dispositivos/i);
        expect(card).toHaveTextContent(/avisos activados/i);
    });

    // R-458: las tarjetas de suscripciones no cambian al anadir el contador de miembros.
    it("mantiene 'Suscripciones activas' en 12 y 'Suscripciones deshabilitadas' en 3", async () => {
        renderPage();

        expect(await screen.findByText("Suscripciones activas")).toBeInTheDocument();
        expect(screen.getByText("Suscripciones activas").parentElement).toHaveTextContent("12");
        expect(screen.getByText("Suscripciones deshabilitadas").parentElement).toHaveTextContent("3");
    });
});
