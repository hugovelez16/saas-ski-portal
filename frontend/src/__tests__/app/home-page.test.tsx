import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import HomePage from "@/app/home/page";
import { useAuth } from "@/context/AuthContext";
import { clearSessionHint } from "@/lib/session-hint";
import type { UserProfile } from "@/lib/types";

const replace = vi.hoisted(() => vi.fn());

vi.mock("next/navigation", () => ({
    useRouter: () => ({ replace }),
}));

vi.mock("@/context/AuthContext", async () => {
    const actual = await vi.importActual<typeof import("@/context/AuthContext")>("@/context/AuthContext");
    return { ...actual, useAuth: vi.fn() };
});

vi.mock("@/lib/session-hint", () => ({
    SESSION_HINT_COOKIE: "session_hint",
    hasSessionHint: vi.fn(),
    clearSessionHint: vi.fn(),
}));

const baseUser = {
    id: "u1",
    email: "a@b.c",
    firstName: "A",
    lastName: "B",
    role: "worker",
    isActive: true,
    isManager: false,
    createdAt: "2026-01-01T00:00:00",
} as UserProfile;

const withAuth = (user: UserProfile | null, loading: boolean) =>
    vi.mocked(useAuth).mockReturnValue({ user, loading } as ReturnType<typeof useAuth>);

describe("ruta puente /home (issue #436)", () => {
    beforeEach(() => {
        replace.mockClear();
        vi.mocked(clearSessionHint).mockClear();
    });

    it("mientras se comprueba la sesion muestra el splash y no redirige", () => {
        // Issue #436: la ruta puente no debe mostrar "Loading..." sino el splash con role status
        withAuth(null, true);
        render(<HomePage />);

        expect(screen.getByRole("status")).toHaveTextContent("Cargando");
        // Issue #757: la pagina de inicio (ruta puente) no muestra la flecha Volver
        expect(screen.queryByRole("button", { name: "Volver" })).not.toBeInTheDocument();
        expect(screen.queryByText(/loading/i)).toBeNull();
        expect(replace).not.toHaveBeenCalled();
        expect(clearSessionHint).not.toHaveBeenCalled();
    });

    it("con sesion de worker redirige a /dashboard sin mostrar Loading", () => {
        // Issue #436: con sesion se envia al inicio del rol
        withAuth(baseUser, false);
        render(<HomePage />);

        expect(replace).toHaveBeenCalledWith("/dashboard");
        expect(clearSessionHint).not.toHaveBeenCalled();
        expect(screen.queryByText(/loading/i)).toBeNull();
    });

    it("con sesion de responsable redirige a /manager/calendar", () => {
        // Issue #436 + #307: el destino depende del rol activo de la empresa actual
        withAuth({ ...baseUser, isManager: true, activeRole: "manager" } as UserProfile, false);
        render(<HomePage />);

        expect(replace).toHaveBeenCalledWith("/manager/calendar");
        expect(screen.queryByText(/loading/i)).toBeNull();
    });

    it("sin sesion limpia la pista y vuelve a la landing", () => {
        // Issue #436: una pista caducada se borra para no repetir el rebote a /home
        withAuth(null, false);
        render(<HomePage />);

        expect(clearSessionHint).toHaveBeenCalledTimes(1);
        expect(replace).toHaveBeenCalledWith("/");
        expect(screen.queryByText(/loading/i)).toBeNull();
    });
});
