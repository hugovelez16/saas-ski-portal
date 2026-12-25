// Issue #497: el hook devuelve la URL de WhatsApp de soporte con el nombre del usuario
// y la empresa activa. Nunca incluye correo, id de usuario ni activeCompanyId.
import { describe, it, expect, vi, beforeEach } from "vitest";
import type { ReactNode } from "react";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useSupportWhatsAppUrl } from "@/hooks/use-support-whatsapp-url";
import { WHATSAPP_NUMBER } from "@/lib/landing-contact";
import { getMyCompanies } from "@/lib/api/companies";

const fixtures = vi.hoisted(() => ({
    userId: crypto.randomUUID(),
    activeCompanyId: crypto.randomUUID(),
    otherCompanyId: crypto.randomUUID(),
    email: `${crypto.randomUUID()}@example.com`,
    authUser: null as Record<string, unknown> | null,
}));

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => ({ user: fixtures.authUser, loading: false }),
}));

vi.mock("@/lib/api/companies", () => ({
    getMyCompanies: vi.fn(),
}));

const COMPANIES = [
    { id: fixtures.otherCompanyId, name: "Escuela Otra", role: "manager" },
    { id: fixtures.activeCompanyId, name: "Escuela Sierra", role: "manager" },
];

function expectedUrl(message: string): string {
    return `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(message)}`;
}

function renderUrlHook() {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const wrapper = ({ children }: { children: ReactNode }) => (
        <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
    const hook = renderHook(() => useSupportWhatsAppUrl(), { wrapper });
    return { ...hook, client };
}

describe("useSupportWhatsAppUrl (#497)", () => {
    beforeEach(() => {
        vi.mocked(getMyCompanies).mockReset();
        vi.mocked(getMyCompanies).mockResolvedValue(COMPANIES as never);
        fixtures.authUser = {
            id: fixtures.userId,
            email: fixtures.email,
            firstName: "Ana",
            lastName: "Pérez",
            role: "user",
            isPlatformAdmin: false,
            isImpersonated: false,
            activeRole: "manager",
            activeCompanyId: fixtures.activeCompanyId,
        };
    });

    // Issue #497: nombre completo y nombre de la empresa activa en el mensaje; URL exacta de wa.me.
    it("devuelve la URL de wa.me con nombre completo y empresa activa", async () => {
        const { result } = renderUrlHook();

        await waitFor(() =>
            expect(result.current).toBe(
                expectedUrl("Hola, necesito ayuda con Vesotel Jornadas. Soy Ana Pérez de Escuela Sierra."),
            ),
        );
    });

    // Issue #497: se usa la empresa activa, no la primera de la lista ni otra cualquiera.
    it("usa la empresa activa y no otra empresa de la lista", async () => {
        const { result } = renderUrlHook();

        await waitFor(() => expect(result.current).toContain("Escuela%20Sierra"));
        const decoded = decodeURIComponent(result.current.split("?text=")[1]);
        expect(decoded).not.toContain("Escuela Otra");
    });

    // Issue #497: privacidad; el mensaje no expone correo, id de usuario ni activeCompanyId.
    it("el mensaje no contiene el correo, el id de usuario ni el activeCompanyId", async () => {
        const { result } = renderUrlHook();

        await waitFor(() => expect(result.current).toContain("Escuela%20Sierra"));
        const decoded = decodeURIComponent(result.current.split("?text=")[1]);
        expect(decoded).not.toContain(fixtures.email);
        expect(decoded).not.toContain(fixtures.userId);
        expect(decoded).not.toContain(fixtures.activeCompanyId);
    });

    // Issue #497: mientras no llega la lista de empresas, el mensaje solo lleva el nombre.
    it("mientras carga las empresas usa solo el nombre", () => {
        vi.mocked(getMyCompanies).mockReturnValue(new Promise(() => undefined) as never);

        const { result } = renderUrlHook();

        expect(result.current).toBe(expectedUrl("Hola, necesito ayuda con Vesotel Jornadas. Soy Ana Pérez."));
    });

    // Issue #497: sin apellido se usa solo el nombre de pila.
    it("sin apellido usa solo el nombre de pila", async () => {
        fixtures.authUser = { ...fixtures.authUser, lastName: null };

        const { result } = renderUrlHook();

        await waitFor(() =>
            expect(result.current).toBe(
                expectedUrl("Hola, necesito ayuda con Vesotel Jornadas. Soy Ana de Escuela Sierra."),
            ),
        );
    });

    // Issue #497: si la empresa activa no esta en la lista no se nombra ninguna otra.
    it("si la empresa activa no esta en la lista no nombra otra empresa", async () => {
        vi.mocked(getMyCompanies).mockResolvedValue([COMPANIES[0]] as never);

        const { result, client } = renderUrlHook();

        await waitFor(() => expect(client.getQueryData(["myCompanies"])).toEqual([COMPANIES[0]]));
        expect(result.current).toBe(expectedUrl("Hola, necesito ayuda con Vesotel Jornadas. Soy Ana Pérez."));
    });

    // Issue #497: la lista de empresas se consulta con la clave compartida "myCompanies".
    it("consulta las empresas con la queryKey myCompanies", async () => {
        const { client } = renderUrlHook();

        await waitFor(() => expect(client.getQueryData(["myCompanies"])).toEqual(COMPANIES));
        expect(getMyCompanies).toHaveBeenCalledTimes(1);
    });

    // Issue #497: sin usuario autenticado el mensaje es el generico y no se consultan empresas.
    it("sin usuario devuelve el mensaje generico y no consulta empresas", () => {
        fixtures.authUser = null;

        const { result } = renderUrlHook();

        expect(result.current).toBe(expectedUrl("Hola, necesito ayuda con Vesotel Jornadas."));
        expect(getMyCompanies).not.toHaveBeenCalled();
    });
});
