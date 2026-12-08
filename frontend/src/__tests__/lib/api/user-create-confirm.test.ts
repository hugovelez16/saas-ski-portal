import { describe, it, expect, vi, beforeEach } from "vitest";

const { apiMock } = vi.hoisted(() => ({
    apiMock: {
        get: vi.fn(),
        post: vi.fn(),
        put: vi.fn(),
        delete: vi.fn(),
    },
}));

vi.mock("@/lib/api", () => ({
    default: apiMock,
}));

import { createUser } from "@/lib/api/users";

const baseData = {
    email: "nuevo@test.com",
    firstName: "Nuevo",
    lastName: "Usuario",
    companyId: "c-1",
    sendEmail: true,
};

const createdResponse = { id: "u-new", email: "nuevo@test.com", first_name: "Nuevo", last_name: "Usuario" };

describe("createUser confirmOverLimit", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        apiMock.post.mockResolvedValue({ data: createdResponse });
    });

    // #288: al confirmar el cargo extra del plan se envia confirm_over_limit en snake_case.
    it("envia confirm_over_limit: true cuando confirmOverLimit es true", async () => {
        await createUser({ ...baseData, confirmOverLimit: true });

        expect(apiMock.post).toHaveBeenCalledWith("/v2/admin/users", {
            email: "nuevo@test.com",
            first_name: "Nuevo",
            last_name: "Usuario",
            company_id: "c-1",
            send_email: true,
            confirm_over_limit: true,
        });
    });

    // #288: sin confirmacion el body no contiene confirm_over_limit.
    it("no envia confirm_over_limit si no se pasa confirmOverLimit", async () => {
        await createUser(baseData);

        expect(apiMock.post.mock.calls[0][1]).not.toHaveProperty("confirm_over_limit");
    });

    // #288: confirmOverLimit false no viaja en el body.
    it("no envia confirm_over_limit si confirmOverLimit es false", async () => {
        await createUser({ ...baseData, confirmOverLimit: false });

        expect(apiMock.post.mock.calls[0][1]).not.toHaveProperty("confirm_over_limit");
    });
});
