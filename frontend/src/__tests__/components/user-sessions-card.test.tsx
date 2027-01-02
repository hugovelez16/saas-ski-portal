import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { UserSessionsCard } from "@/components/admin/user-sessions-card";

const api = vi.hoisted(() => ({
    listUserSessions: vi.fn(),
    revokeUserSession: vi.fn(),
    revokeAllUserSessions: vi.fn(),
    toast: vi.fn(),
}));

vi.mock("@/lib/api/v2/users", () => ({
    listUserSessions: api.listUserSessions,
    revokeUserSession: api.revokeUserSession,
    revokeAllUserSessions: api.revokeAllUserSessions,
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: api.toast }),
}));

// jsdom no implementa ResizeObserver, que usan los componentes Radix (Dialog).
class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

// Identificadores generados en cada ejecucion; ningun literal con aspecto de secreto.
const USER_ID = crypto.randomUUID();
const SESSION_ACTIVE = crypto.randomUUID();
const SESSION_ACTIVE_2 = crypto.randomUUID();
const SESSION_REVOKED = crypto.randomUUID();
const SESSION_EXPIRED = crypto.randomUUID();
const SESSION_NO_DEVICE = crypto.randomUUID();

const ACTIVE_DEVICE = "Chrome en Linux";
const ACTIVE_IP = "10.0.0.5";
const ACTIVE_2_DEVICE = "Firefox en Windows";
const ACTIVE_2_IP = "10.0.0.6";
const REVOKED_DEVICE = "Safari en macOS";
const REVOKED_IP = "10.0.0.7";
const EXPIRED_DEVICE = "Edge en Windows";
const EXPIRED_IP = "10.0.0.8";

const NOW = "2027-01-02T10:00:00Z";
const EARLIER = "2027-01-01T08:00:00Z";

function buildSession(overrides: Record<string, unknown>) {
    return {
        id: SESSION_ACTIVE,
        device_name: ACTIVE_DEVICE,
        ip_address: ACTIVE_IP,
        is_active: true,
        revoked_at: null,
        last_active: NOW,
        created_at: EARLIER,
        ...overrides,
    };
}

function sessionsMix() {
    return [
        buildSession({}),
        buildSession({ id: SESSION_ACTIVE_2, device_name: ACTIVE_2_DEVICE, ip_address: ACTIVE_2_IP }),
        buildSession({
            id: SESSION_REVOKED,
            device_name: REVOKED_DEVICE,
            ip_address: REVOKED_IP,
            is_active: false,
            revoked_at: NOW,
        }),
        buildSession({
            id: SESSION_EXPIRED,
            device_name: EXPIRED_DEVICE,
            ip_address: EXPIRED_IP,
            is_active: false,
            revoked_at: null,
        }),
    ];
}

function renderCard() {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false } },
    });
    return render(
        <QueryClientProvider client={queryClient}>
            <UserSessionsCard userId={USER_ID} />
        </QueryClientProvider>
    );
}

function rowOf(deviceName: string): HTMLElement {
    return screen.getByText(deviceName).closest("li") as HTMLElement;
}

describe("UserSessionsCard: lista de sesiones", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        api.listUserSessions.mockResolvedValue(sessionsMix());
        api.revokeUserSession.mockResolvedValue({ message: "Sesion cerrada" });
        api.revokeAllUserSessions.mockResolvedValue({ message: "Sesiones cerradas", revoked_count: 2 });
    });

    it("muestra el titulo y una fila por sesion con dispositivo e IP", async () => {
        // Seccion 1 (lista): cada sesion es un listitem con dispositivo e IP.
        renderCard();

        expect(await screen.findByText("Sesiones")).toBeInTheDocument();

        const items = await screen.findAllByRole("listitem");
        expect(items).toHaveLength(4);

        const row = rowOf(ACTIVE_DEVICE);
        expect(row).toHaveTextContent(ACTIVE_DEVICE);
        expect(row).toHaveTextContent(ACTIVE_IP);
        expect(rowOf(REVOKED_DEVICE)).toHaveTextContent(REVOKED_IP);
        expect(rowOf(EXPIRED_DEVICE)).toHaveTextContent(EXPIRED_IP);
    });

    it("muestra 'Dispositivo desconocido' cuando device_name es null", async () => {
        // Seccion 1 (lista): device_name null se muestra como "Dispositivo desconocido".
        api.listUserSessions.mockResolvedValue([
            buildSession({ id: SESSION_NO_DEVICE, device_name: null, ip_address: ACTIVE_IP }),
        ]);
        renderCard();

        const row = await screen.findByText("Dispositivo desconocido");
        expect(row.closest("li")).toHaveTextContent(ACTIVE_IP);
    });

    it("muestra la insignia de estado correcta por sesion", async () => {
        // Seccion 1 (lista): Activa si no esta revocada y is_active; Revocada si revoked_at no es nulo;
        // Caducada si is_active es false y revoked_at es nulo.
        renderCard();
        await screen.findAllByRole("listitem");

        expect(within(rowOf(ACTIVE_DEVICE)).getByText("Activa")).toBeInTheDocument();
        expect(within(rowOf(ACTIVE_2_DEVICE)).getByText("Activa")).toBeInTheDocument();
        expect(within(rowOf(REVOKED_DEVICE)).getByText("Revocada")).toBeInTheDocument();
        expect(within(rowOf(EXPIRED_DEVICE)).getByText("Caducada")).toBeInTheDocument();
    });

    it("muestra el boton 'Cerrar sesion' solo en las filas activas", async () => {
        // Seccion 1 (lista): el boton de cerrar solo aparece en sesiones activas.
        renderCard();
        await screen.findAllByRole("listitem");

        const activeButtons = within(rowOf(ACTIVE_DEVICE)).getAllByRole("button", { name: /^Cerrar sesión/ });
        expect(activeButtons).toHaveLength(1);

        expect(within(rowOf(REVOKED_DEVICE)).queryByRole("button", { name: /^Cerrar sesión/ })).toBeNull();
        expect(within(rowOf(EXPIRED_DEVICE)).queryByRole("button", { name: /^Cerrar sesión/ })).toBeNull();
    });
});

describe("UserSessionsCard: lista vacia", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        api.revokeAllUserSessions.mockResolvedValue({ message: "Sesiones cerradas", revoked_count: 0 });
    });

    it("muestra 'No hay sesiones registradas' si no hay sesiones", async () => {
        // Seccion 2 (sin sesiones): mensaje de lista vacia.
        api.listUserSessions.mockResolvedValue([]);
        renderCard();

        expect(await screen.findByText("No hay sesiones registradas")).toBeInTheDocument();
        expect(screen.queryAllByRole("listitem")).toHaveLength(0);
    });
});

describe("UserSessionsCard: cerrar una sesion", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        api.revokeUserSession.mockResolvedValue({ message: "Sesion cerrada" });
        api.revokeAllUserSessions.mockResolvedValue({ message: "Sesiones cerradas", revoked_count: 1 });
    });

    it("cancelar el dialogo no llama a la API", async () => {
        // Seccion 3 (cerrar una): el dialogo de confirmacion protege la accion; cancelar no revoca.
        api.listUserSessions.mockResolvedValue([buildSession({})]);
        renderCard();

        const closeButton = await screen.findByRole("button", { name: /^Cerrar sesión/ });
        fireEvent.click(closeButton);

        const dialog = await screen.findByRole("dialog");
        fireEvent.click(within(dialog).getByRole("button", { name: "Cancelar" }));

        await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
        expect(api.revokeUserSession).not.toHaveBeenCalled();
        expect(api.listUserSessions).toHaveBeenCalledTimes(1);
    });

    it("confirmar llama a revokeUserSession, vuelve a pedir la lista y muestra la fila como Revocada", async () => {
        // Seccion 3 (cerrar una): confirmar revoca la sesion y refresca la lista.
        api.listUserSessions
            .mockResolvedValueOnce([buildSession({})])
            .mockResolvedValue([buildSession({ is_active: false, revoked_at: NOW })]);
        renderCard();

        const closeButton = await screen.findByRole("button", { name: /^Cerrar sesión/ });
        fireEvent.click(closeButton);

        const dialog = await screen.findByRole("dialog");
        fireEvent.click(within(dialog).getByRole("button", { name: "Cerrar sesión" }));

        await waitFor(() => expect(api.revokeUserSession).toHaveBeenCalledTimes(1));
        expect(api.revokeUserSession).toHaveBeenCalledWith(USER_ID, SESSION_ACTIVE);

        await waitFor(() => expect(api.listUserSessions).toHaveBeenCalledTimes(2));
        await waitFor(() => expect(within(rowOf(ACTIVE_DEVICE)).getByText("Revocada")).toBeInTheDocument());
    });
});

describe("UserSessionsCard: cerrar todas las sesiones", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        api.revokeUserSession.mockResolvedValue({ message: "Sesion cerrada" });
        api.revokeAllUserSessions.mockResolvedValue({ message: "Sesiones cerradas", revoked_count: 2 });
    });

    it("el boton 'Cerrar todas' solo aparece si hay alguna sesion activa", async () => {
        // Seccion 4 (cerrar todas): visible solo con alguna sesion activa.
        api.listUserSessions.mockResolvedValue([
            buildSession({
                id: SESSION_REVOKED,
                is_active: false,
                revoked_at: NOW,
            }),
        ]);
        renderCard();
        await screen.findAllByRole("listitem");

        expect(screen.queryByRole("button", { name: "Cerrar todas" })).toBeNull();
    });

    it("confirmar 'Cerrar todas' llama a revokeAllUserSessions y refresca la lista", async () => {
        // Seccion 4 (cerrar todas): confirmar revoca todas las sesiones y vuelve a pedir la lista.
        api.listUserSessions
            .mockResolvedValueOnce(sessionsMix())
            .mockResolvedValue(sessionsMix().map((s) => ({ ...s, is_active: false, revoked_at: NOW })));
        renderCard();
        await screen.findAllByRole("listitem");

        fireEvent.click(screen.getByRole("button", { name: "Cerrar todas" }));

        const dialog = await screen.findByRole("dialog");
        fireEvent.click(within(dialog).getByRole("button", { name: "Cerrar todas" }));

        await waitFor(() => expect(api.revokeAllUserSessions).toHaveBeenCalledTimes(1));
        expect(api.revokeAllUserSessions).toHaveBeenCalledWith(USER_ID);

        await waitFor(() => expect(api.listUserSessions).toHaveBeenCalledTimes(2));
    });
});

describe("UserSessionsCard: errores", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        api.revokeAllUserSessions.mockResolvedValue({ message: "Sesiones cerradas", revoked_count: 0 });
    });

    it("error al cerrar una sesion (404) muestra el detalle en role=alert dentro de la tarjeta", async () => {
        // Seccion 5 (error al cerrar): el detalle del backend se muestra en un alert de la tarjeta.
        api.listUserSessions.mockResolvedValue([buildSession({})]);
        api.revokeUserSession.mockRejectedValueOnce({
            response: { status: 404, data: { detail: "Session not found" } },
        });
        renderCard();

        const closeButton = await screen.findByRole("button", { name: /^Cerrar sesión/ });
        fireEvent.click(closeButton);

        const dialog = await screen.findByRole("dialog");
        fireEvent.click(within(dialog).getByRole("button", { name: "Cerrar sesión" }));

        const alert = await screen.findByRole("alert");
        expect(alert).toHaveTextContent("Session not found");
    });

    it("error al cargar (403) muestra el detalle en role=alert, boton Reintentar y no muestra lista vacia", async () => {
        // Seccion 6 (error al cargar): 403 con detalle; no debe confundirse con una lista vacia.
        api.listUserSessions
            .mockRejectedValueOnce({ response: { status: 403, data: { detail: "No autorizado" } } })
            .mockResolvedValue([buildSession({})]);
        renderCard();

        const alert = await screen.findByRole("alert");
        expect(alert).toHaveTextContent("No autorizado");
        expect(screen.queryByText("No hay sesiones registradas")).toBeNull();

        fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));

        await waitFor(() => expect(api.listUserSessions).toHaveBeenCalledTimes(2));
        expect(await screen.findByText(ACTIVE_DEVICE)).toBeInTheDocument();
        expect(screen.queryByRole("alert")).toBeNull();
    });
});
