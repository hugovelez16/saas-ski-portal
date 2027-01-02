import { describe, it, expect } from "vitest";
import { isPlatformAdminUser } from "@/context/AuthContext";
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

describe("isPlatformAdminUser", () => {
    // R-ACC-26: el PA es el usuario con role admin
    it("es true para el platform admin", () => {
        expect(isPlatformAdminUser(platformAdmin)).toBe(true);
    });

    it("es true para un usuario con role admin", () => {
        expect(isPlatformAdminUser({ ...baseUser, role: "admin" })).toBe(true);
    });

    it("es false para un usuario que no es platform admin", () => {
        expect(isPlatformAdminUser(baseUser)).toBe(false);
        expect(isPlatformAdminUser({ ...baseUser, isManager: true, activeRole: "manager" })).toBe(false);
    });

    it("es false sin usuario", () => {
        expect(isPlatformAdminUser(null)).toBe(false);
        expect(isPlatformAdminUser(undefined)).toBe(false);
    });
});
