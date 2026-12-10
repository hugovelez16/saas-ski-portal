import { describe, it, expect, vi, beforeEach } from "vitest";
import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { UserEditDialog } from "@/components/admin/user-edit-dialog";
import type { User } from "@/lib/types";

const mockUpdateUser = vi.fn();
const mockUseAuth = vi.fn();

vi.mock("@/lib/api/users", () => ({
    updateUser: (...args: any[]) => mockUpdateUser(...args),
    resetUser2fa: vi.fn(),
}));

vi.mock("@/context/AuthContext", () => ({
    useAuth: () => mockUseAuth(),
}));

vi.mock("@/hooks/use-permissions", () => ({
    usePermissions: () => ({
        isPlatformAdmin: true,
        isReadOnlyView: false,
    }),
}));

vi.mock("@/hooks/use-toast", () => ({
    useToast: () => ({ toast: vi.fn() }),
}));

const baseUser: User = {
    id: "u-1",
    email: "user@example.com",
    firstName: "Ana",
    lastName: "Lopez",
    role: "user",
    isActive: true,
    createdAt: "2026-01-01T00:00:00Z",
};

function renderDialog(target: User) {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    return render(
        <QueryClientProvider client={queryClient}>
            <UserEditDialog user={target} trigger={<button type="button">Open Edit</button>} />
        </QueryClientProvider>
    );
}

describe("UserEditDialog", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockUseAuth.mockReturnValue({ user: { id: "pa-1", role: "admin" } });
        mockUpdateUser.mockResolvedValue({ ...baseUser });
    });

    it("no muestra selector de rol al editar un usuario normal y envia payload sin role", async () => {
        renderDialog(baseUser);

        fireEvent.click(screen.getByRole("button", { name: "Open Edit" }));

        expect(screen.queryByText("Role")).not.toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: "Save Changes" }));

        await waitFor(() => {
            expect(mockUpdateUser).toHaveBeenCalledTimes(1);
        });
        const [, payload] = mockUpdateUser.mock.calls[0];
        expect(payload).not.toHaveProperty("role");
    });

    it("permite degradar a otro PA pero no envia role='admin' si no se degrada", async () => {
        renderDialog({ ...baseUser, id: "pa-2", role: "admin" });

        fireEvent.click(screen.getByRole("button", { name: "Open Edit" }));

        expect(screen.getByText("Role")).toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: "Save Changes" }));

        await waitFor(() => {
            expect(mockUpdateUser).toHaveBeenCalledTimes(1);
        });
        const [, payload] = mockUpdateUser.mock.calls[0];
        expect(payload).not.toHaveProperty("role");
    });

    it("oculta el selector de rol cuando el PA se edita a si mismo", async () => {
        renderDialog({ ...baseUser, id: "pa-1", role: "admin" });

        fireEvent.click(screen.getByRole("button", { name: "Open Edit" }));

        expect(screen.queryByText("Role")).not.toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: "Save Changes" }));

        await waitFor(() => {
            expect(mockUpdateUser).toHaveBeenCalledTimes(1);
        });
        const [, payload] = mockUpdateUser.mock.calls[0];
        expect(payload).not.toHaveProperty("role");
    });
});
