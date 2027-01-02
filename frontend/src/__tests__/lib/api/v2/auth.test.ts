import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api", () => ({
    default: {
        get: vi.fn(),
        post: vi.fn(),
        delete: vi.fn(),
    },
}));

import api from "@/lib/api";
import {
    activate2faV2,
    devLoginV2,
    disable2faV2,
    forgotPasswordV2,
    listSessionsV2,
    loginWithPasswordV2,
    logoutV2,
    refreshTokenV2,
    resetPasswordV2,
    revokeSessionV2,
    setup2faV2,
    stopImpersonationV2,
    switchScopeV2,
    verify2faV2,
} from "@/lib/api/v2/auth";

const mockedApi = vi.mocked(api);

describe("Auth v2 API client", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it("devLoginV2 posts to /v2/auth/dev-login", async () => {
        (mockedApi.post as any).mockResolvedValue({ data: { access_token: "cookie", token_type: "bearer", requires_2fa: false } });
        const res = await devLoginV2();
        expect(mockedApi.post).toHaveBeenCalledWith("/v2/auth/dev-login");
        expect(res.requires_2fa).toBe(false);
    });

    it("loginWithPasswordV2 posts form data to /v2/auth/token", async () => {
        const form = new URLSearchParams();
        form.append("username", "user@vesotel.com");
        form.append("password", crypto.randomUUID());
        (mockedApi.post as any).mockResolvedValue({ data: { access_token: "cookie", token_type: "bearer", requires_2fa: true } });

        const res = await loginWithPasswordV2(form);
        expect(mockedApi.post).toHaveBeenCalledWith("/v2/auth/token", form, {
            headers: { "Content-Type": "application/x-www-form-urlencoded" },
        });
        expect(res.requires_2fa).toBe(true);
    });

    it("verify2faV2 posts snake_case body to /v2/auth/verify-2fa", async () => {
        (mockedApi.post as any).mockResolvedValue({ data: { access_token: "cookie", token_type: "bearer", requires_2fa: false } });
        await verify2faV2({ code: "123456", company_id: "c1" });
        expect(mockedApi.post).toHaveBeenCalledWith("/v2/auth/verify-2fa", { code: "123456", company_id: "c1" });
    });

    it("refreshTokenV2 and logoutV2 call /v2/auth endpoints", async () => {
        (mockedApi.post as any).mockResolvedValue({ data: {} });
        await refreshTokenV2();
        await logoutV2();
        expect(mockedApi.post).toHaveBeenNthCalledWith(1, "/v2/auth/refresh-token");
        expect(mockedApi.post).toHaveBeenNthCalledWith(2, "/v2/auth/logout");
    });

    it("2FA v2 endpoints call /v2/auth/2fa/*", async () => {
        (mockedApi.post as any).mockResolvedValue({ data: { secret: "S", qr_code_uri: "otpauth://x" } });
        const setup = await setup2faV2();
        await activate2faV2("123456");
        await disable2faV2("654321");
        expect(setup.qr_code_uri).toBe("otpauth://x");
        expect(mockedApi.post).toHaveBeenNthCalledWith(1, "/v2/auth/2fa/setup");
        expect(mockedApi.post).toHaveBeenNthCalledWith(2, "/v2/auth/2fa/activate", { code: "123456" });
        expect(mockedApi.post).toHaveBeenNthCalledWith(3, "/v2/auth/2fa/disable", { code: "654321" });
    });

    it("sessions and password reset v2 endpoints call /v2/auth/*", async () => {
        const token = crypto.randomUUID();
        const newPassword = crypto.randomUUID();
        (mockedApi.get as any).mockResolvedValue({ data: [] });
        (mockedApi.delete as any).mockResolvedValue({ data: { message: "Session revoked" } });
        (mockedApi.post as any).mockResolvedValue({ data: { message: "ok" } });

        await listSessionsV2();
        await revokeSessionV2("s-1");
        await forgotPasswordV2("user@vesotel.com");
        await resetPasswordV2({ token, new_password: newPassword });

        expect(mockedApi.get).toHaveBeenCalledWith("/v2/auth/sessions");
        expect(mockedApi.delete).toHaveBeenCalledWith("/v2/auth/sessions/s-1");
        expect(mockedApi.post).toHaveBeenCalledWith("/v2/auth/forgot-password", { email: "user@vesotel.com" });
        expect(mockedApi.post).toHaveBeenCalledWith("/v2/auth/reset-password", { token, new_password: newPassword });
    });

    it("switchScopeV2 and stopImpersonationV2 call /v2/auth/*", async () => {
        (mockedApi.post as any).mockResolvedValue({ data: { access_token: "cookie", token_type: "bearer" } });
        await switchScopeV2({ company_id: "c-2", view_as: "worker" });
        await stopImpersonationV2();

        expect(mockedApi.post).toHaveBeenNthCalledWith(1, "/v2/auth/switch-scope", {
            company_id: "c-2",
            view_as: "worker",
        });
        expect(mockedApi.post).toHaveBeenNthCalledWith(2, "/v2/auth/stop-impersonation");
    });

    // #673: el intento automatico de login de desarrollo pide modo silencioso
    it("devLoginV2 con silent envia meta.silent al cliente HTTP", async () => {
        (mockedApi.post as any).mockResolvedValue({ data: { access_token: "cookie", token_type: "bearer", requires_2fa: false } });
        const res = await devLoginV2({ silent: true });
        expect(mockedApi.post).toHaveBeenCalledWith("/v2/auth/dev-login", undefined, { meta: { silent: true } });
        expect(res.requires_2fa).toBe(false);
    });
});
