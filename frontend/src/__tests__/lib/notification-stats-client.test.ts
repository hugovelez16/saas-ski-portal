import { describe, it, expect, vi, beforeEach } from "vitest";

// Cliente v2 de contadores de notificaciones. Se mockea el cliente HTTP base (@/lib/api)
// para comprobar el mapeo snake_case -> camelCase de la respuesta.

const { apiGet } = vi.hoisted(() => ({
    apiGet: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
    default: { get: apiGet },
}));

import { getNotificationStats } from "@/lib/api/v2/notification-stats";

function buildWire(overrides: Record<string, unknown> = {}) {
    return {
        company_id: "c-1",
        from: "2026-01-01T00:00:00Z",
        to: "2026-01-31T23:59:59Z",
        sent: 8,
        failed: 2,
        discarded: 1,
        pending: 4,
        by_kind: {
            reserva: { sent: 5, failed: 1 },
        },
        subscriptions: { active: 12, disabled: 3 },
        members_with_active_push: 3,
        active_members: 10,
        ...overrides,
    };
}

describe("getNotificationStats (cliente v2)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    // R-458: los dos contadores de miembros llegan en snake_case y se exponen en camelCase.
    it("mapea members_with_active_push y active_members a membersWithActivePush y activeMembers", async () => {
        apiGet.mockResolvedValue({ data: buildWire() });

        const stats = await getNotificationStats("c-1", { from: "2026-01-01", to: "2026-01-31" });

        expect(stats.membersWithActivePush).toBe(3);
        expect(stats.activeMembers).toBe(10);
        expect(stats).not.toHaveProperty("members_with_active_push");
        expect(stats).not.toHaveProperty("active_members");
    });

    // R-458: el mapeo de los contadores ya existentes no cambia.
    it("mantiene el mapeo de sent, failed, pending y subscriptions", async () => {
        apiGet.mockResolvedValue({ data: buildWire() });

        const stats = await getNotificationStats("c-1");

        expect(stats.companyId).toBe("c-1");
        expect(stats.sent).toBe(8);
        expect(stats.failed).toBe(2);
        expect(stats.discarded).toBe(1);
        expect(stats.pending).toBe(4);
        expect(stats.byKind).toEqual({ reserva: { sent: 5, failed: 1 } });
        expect(stats.subscriptions).toEqual({ active: 12, disabled: 3 });
    });

    // R-458: un valor 0 se conserva (no se sustituye por undefined ni se omite).
    it("conserva membersWithActivePush en 0 cuando el backend lo devuelve a 0", async () => {
        apiGet.mockResolvedValue({
            data: buildWire({ members_with_active_push: 0, active_members: 5 }),
        });

        const stats = await getNotificationStats("c-1");

        expect(stats.membersWithActivePush).toBe(0);
        expect(stats.activeMembers).toBe(5);
    });

    // Contrato de la peticion: ruta por empresa y fechas YYYY-MM-DD como query.
    it("llama a la ruta de la empresa con from y to como query", async () => {
        apiGet.mockResolvedValue({ data: buildWire() });

        await getNotificationStats("c-1", { from: "2026-02-01", to: "2026-02-28" });

        expect(apiGet).toHaveBeenCalledWith(
            "/v2/admin/companies/c-1/notification-stats",
            { params: { from: "2026-02-01", to: "2026-02-28" } }
        );
    });

    // Error del backend (p. ej. 403 si no es platform admin) se propaga al llamador.
    it("propaga el error cuando la peticion falla con 403", async () => {
        const error = Object.assign(new Error("Forbidden"), { response: { status: 403 } });
        apiGet.mockRejectedValue(error);

        await expect(getNotificationStats("c-1")).rejects.toBe(error);
    });
});
