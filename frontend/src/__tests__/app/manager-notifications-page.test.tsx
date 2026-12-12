import React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ManagerNotificationsPage from "@/app/(app)/manager/notifications/page";
import { useAuth } from "@/context/AuthContext";
import { getCompany } from "@/lib/api/companies";
import type { CompanyResponse, UserProfile } from "@/lib/types";

const EMPRESA_ID = crypto.randomUUID();
const USUARIO_ID = crypto.randomUUID();

const MENSAJE_SUPLANTACION = "En modo suplantación (solo lectura) no se pueden enviar avisos.";
const MENSAJE_SOLO_MANAGER = "Solo el manager de la empresa puede enviar avisos al equipo.";

vi.mock("@/context/AuthContext", () => ({
    useAuth: vi.fn(),
}));

vi.mock("@/lib/api/companies", () => ({
    getCompany: vi.fn(),
}));

vi.mock("@/components/push/broadcast-form", () => ({
    BroadcastForm: ({ companyId }: { companyId: string }) => (
        <div data-testid="broadcast-form" data-company-id={companyId} />
    ),
}));

function crearUsuario(overrides: Partial<UserProfile> = {}): UserProfile {
    return {
        id: USUARIO_ID,
        email: "usuario@example.test",
        firstName: "Nombre",
        lastName: "Prueba",
        role: "user",
        isActive: true,
        isPlatformAdmin: false,
        activeCompanyId: EMPRESA_ID,
        activeRole: "manager",
        isImpersonated: false,
        isReadOnlyView: false,
        createdAt: "2026-01-01T00:00:00Z",
        ...overrides,
    };
}

function crearEmpresa(): CompanyResponse {
    return {
        id: EMPRESA_ID,
        name: "Empresa de prueba",
        taxConfig: {},
    };
}

function renderPagina(user: UserProfile) {
    vi.mocked(useAuth).mockReturnValue({
        user,
        loading: false,
    } as unknown as ReturnType<typeof useAuth>);

    const client = new QueryClient({
        defaultOptions: {
            queries: { retry: false },
        },
    });

    return render(
        <QueryClientProvider client={client}>
            <ManagerNotificationsPage />
        </QueryClientProvider>,
    );
}

describe("ManagerNotificationsPage (R-ACC-66, R-ACC-68): aviso en modo suplantacion", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        vi.mocked(getCompany).mockResolvedValue(crearEmpresa());
    });

    it("muestra el mensaje de suplantacion al suplantar a un manager", async () => {
        renderPagina(
            crearUsuario({
                activeRole: "manager",
                isPlatformAdmin: false,
                isImpersonated: true,
                isReadOnlyView: true,
            }),
        );

        expect(await screen.findByText(MENSAJE_SUPLANTACION)).toBeInTheDocument();
        expect(screen.queryByText(MENSAJE_SOLO_MANAGER)).not.toBeInTheDocument();
        expect(screen.queryByTestId("broadcast-form")).not.toBeInTheDocument();
    });

    it("muestra el mensaje de suplantacion en vista de solo lectura aunque el rol sea worker", async () => {
        renderPagina(
            crearUsuario({
                activeRole: "worker",
                isPlatformAdmin: false,
                isImpersonated: true,
                isReadOnlyView: true,
            }),
        );

        expect(await screen.findByText(MENSAJE_SUPLANTACION)).toBeInTheDocument();
        expect(screen.queryByText(MENSAJE_SOLO_MANAGER)).not.toBeInTheDocument();
        expect(screen.queryByTestId("broadcast-form")).not.toBeInTheDocument();
    });

    it("muestra el mensaje de rol a un worker sin suplantacion", async () => {
        renderPagina(
            crearUsuario({
                activeRole: "worker",
                isPlatformAdmin: false,
                isImpersonated: false,
                isReadOnlyView: false,
            }),
        );

        expect(await screen.findByText(MENSAJE_SOLO_MANAGER)).toBeInTheDocument();
        expect(screen.queryByText(MENSAJE_SUPLANTACION)).not.toBeInTheDocument();
        expect(screen.queryByTestId("broadcast-form")).not.toBeInTheDocument();
    });

    it("muestra el formulario de difusion a un manager real", async () => {
        renderPagina(
            crearUsuario({
                activeRole: "manager",
                isPlatformAdmin: false,
                isImpersonated: false,
                isReadOnlyView: false,
            }),
        );

        const form = await screen.findByTestId("broadcast-form");
        expect(form).toHaveAttribute("data-company-id", EMPRESA_ID);
        expect(screen.queryByText(MENSAJE_SUPLANTACION)).not.toBeInTheDocument();
        expect(screen.queryByText(MENSAJE_SOLO_MANAGER)).not.toBeInTheDocument();
    });

    it("muestra el formulario de difusion al administrador de plataforma actuando", async () => {
        renderPagina(
            crearUsuario({
                role: "admin",
                isPlatformAdmin: true,
                activeRole: null,
                isImpersonated: false,
                isReadOnlyView: false,
            }),
        );

        const form = await screen.findByTestId("broadcast-form");
        expect(form).toHaveAttribute("data-company-id", EMPRESA_ID);
        expect(screen.queryByText(MENSAJE_SUPLANTACION)).not.toBeInTheDocument();
        expect(screen.queryByText(MENSAJE_SOLO_MANAGER)).not.toBeInTheDocument();
    });
});
