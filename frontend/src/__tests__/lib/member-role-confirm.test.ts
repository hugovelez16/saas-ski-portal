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

import { setMemberRole } from "@/lib/api/v2/members";
import { updateMemberRole } from "@/lib/api/companies";

const COMPANY_ID = "c-1";
const USER_ID = "u-1";
const ROLE_URL = `/v2/companies/${COMPANY_ID}/members/${USER_ID}/role`;

const memberResponse = {
    user_id: USER_ID,
    company_id: COMPANY_ID,
    role: "manager",
    is_active: true,
};

describe("setMemberRole (v2)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        apiMock.put.mockResolvedValue({ data: memberResponse });
    });

    // #288: sin confirmacion el body es solo {role}; no se anade confirm_over_limit.
    it("envia solo {role} cuando no se pasan opciones", async () => {
        await setMemberRole(COMPANY_ID, USER_ID, "manager");

        expect(apiMock.put).toHaveBeenCalledTimes(1);
        expect(apiMock.put).toHaveBeenCalledWith(ROLE_URL, { role: "manager" });
        expect(apiMock.put.mock.calls[0][1]).not.toHaveProperty("confirm_over_limit");
    });

    // #288: con confirmacion del cargo por superar el plan se envia confirm_over_limit: true.
    it("anade confirm_over_limit: true cuando confirmOverLimit es true", async () => {
        await setMemberRole(COMPANY_ID, USER_ID, "manager", { confirmOverLimit: true });

        expect(apiMock.put).toHaveBeenCalledWith(ROLE_URL, { role: "manager", confirm_over_limit: true });
    });

    // #288: confirmOverLimit false equivale a no confirmar: la clave no viaja.
    it("no anade confirm_over_limit cuando confirmOverLimit es false", async () => {
        await setMemberRole(COMPANY_ID, USER_ID, "worker", { confirmOverLimit: false });

        expect(apiMock.put.mock.calls[0][1]).toEqual({ role: "worker" });
    });
});

describe("updateMemberRole (companies)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        apiMock.put.mockResolvedValue({ data: memberResponse });
    });

    // #288: updateMemberRole sin opciones mantiene el body {role}.
    it("envia {role} sin confirm_over_limit si no se pasan opciones", async () => {
        await updateMemberRole(COMPANY_ID, USER_ID, "manager");

        expect(apiMock.put).toHaveBeenCalledWith(ROLE_URL, { role: "manager" });
    });

    // #288: el dialogo de cambio de rol reenvia la confirmacion del cargo extra.
    it("reenvia confirmOverLimit como confirm_over_limit en el body", async () => {
        await updateMemberRole(COMPANY_ID, USER_ID, "manager", { confirmOverLimit: true });

        expect(apiMock.put).toHaveBeenCalledWith(ROLE_URL, { role: "manager", confirm_over_limit: true });
    });
});
