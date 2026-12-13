import { describe, it, expect } from "vitest";
import { isActingPlatformAdmin } from "@/context/AuthContext";
import type { UserProfile } from "@/lib/types";

const baseUser = {
    id: "u-pa",
    email: "pa@x.com",
    firstName: "A",
    lastName: "B",
    role: "user",
    isActive: true,
    isManager: false,
    createdAt: "2026-01-01T00:00:00",
} as UserProfile;

const platformAdmin = { ...baseUser, role: "admin", isPlatformAdmin: true } as UserProfile;

describe("isActingPlatformAdmin", () => {
    // R-ACC-26: el PA sin "ver como" actua como platform admin
    it("es true para el platform admin sin viewAs", () => {
        expect(isActingPlatformAdmin(platformAdmin)).toBe(true);
        expect(isActingPlatformAdmin({ ...platformAdmin, viewAs: null })).toBe(true);
    });

    it("es true para un usuario con role admin sin viewAs", () => {
        expect(isActingPlatformAdmin({ ...baseUser, role: "admin" })).toBe(true);
    });

    // "ver como": el PA en modo manager o worker no actua como PA
    it("es false para el platform admin en ver como manager", () => {
        expect(isActingPlatformAdmin({ ...platformAdmin, viewAs: "manager", activeRole: "manager" })).toBe(false);
    });

    it("es false para el platform admin en ver como worker", () => {
        expect(isActingPlatformAdmin({ ...platformAdmin, viewAs: "worker", activeRole: "worker" })).toBe(false);
    });

    it("es false para un usuario que no es platform admin", () => {
        expect(isActingPlatformAdmin(baseUser)).toBe(false);
        expect(isActingPlatformAdmin({ ...baseUser, isManager: true, activeRole: "manager" })).toBe(false);
    });

    it("es false sin usuario", () => {
        expect(isActingPlatformAdmin(null)).toBe(false);
        expect(isActingPlatformAdmin(undefined)).toBe(false);
    });
});
