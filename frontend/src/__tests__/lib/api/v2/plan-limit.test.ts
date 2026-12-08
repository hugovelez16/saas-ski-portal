import { describe, it, expect } from "vitest";
import { getPlanLimitFromError } from "@/lib/api/v2/plan-limit";

const confirmation = {
    code: "plan_limit_confirmation_required",
    plan: "pista_verde",
    role: "worker",
    extra_cost: 9,
};

describe("getPlanLimitFromError", () => {
    it("devuelve el payload de un 409 de confirmacion", () => {
        expect(getPlanLimitFromError({ response: { status: 409, data: { detail: "x", plan_limit: confirmation } } })).toEqual(
            confirmation
        );
    });

    it("devuelve el payload de un 409 de limite duro", () => {
        const hard = { code: "plan_hard_limit", plan: "pista_roja", limit: 50, contact_plan: "pista_negra" };
        expect(getPlanLimitFromError({ response: { status: 409, data: { detail: "x", plan_limit: hard } } })).toEqual(hard);
    });

    it("devuelve null para un 409 sin plan_limit (planes personalizados)", () => {
        expect(getPlanLimitFromError({ response: { status: 409, data: { detail: "Conflicto" } } })).toBeNull();
    });

    it("devuelve null para otros estados o codigos desconocidos", () => {
        expect(getPlanLimitFromError({ response: { status: 403, data: { plan_limit: confirmation } } })).toBeNull();
        expect(
            getPlanLimitFromError({ response: { status: 409, data: { plan_limit: { code: "otro" } } } })
        ).toBeNull();
        expect(getPlanLimitFromError(new Error("red"))).toBeNull();
        expect(getPlanLimitFromError(undefined)).toBeNull();
    });
});
