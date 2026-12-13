import { describe, it, expect, afterEach } from "vitest";
import { SESSION_HINT_COOKIE, clearSessionHint, hasSessionHint } from "@/lib/session-hint";

describe("session-hint (issue #436)", () => {
    afterEach(() => {
        document.cookie = `${SESSION_HINT_COOKIE}=; Max-Age=0; Path=/`;
    });

    it("usa la cookie session_hint", () => {
        // Issue #436: nombre de la cookie que el proxy lee en la raiz
        expect(SESSION_HINT_COOKIE).toBe("session_hint");
    });

    it("hasSessionHint solo es true con el valor 1", () => {
        // Issue #436: cualquier otro valor (o ausencia) no cuenta como pista de sesion
        expect(hasSessionHint("1")).toBe(true);
        expect(hasSessionHint("0")).toBe(false);
        expect(hasSessionHint("true")).toBe(false);
        expect(hasSessionHint("")).toBe(false);
        expect(hasSessionHint(undefined)).toBe(false);
    });

    it("clearSessionHint elimina la cookie session_hint del navegador", () => {
        // Issue #436: al caducar o cerrar sesion la pista debe desaparecer
        document.cookie = "session_hint=1; Path=/";
        expect(document.cookie).toContain("session_hint=1");

        clearSessionHint();

        expect(document.cookie).not.toContain("session_hint=1");
    });

    it("clearSessionHint no falla si la cookie no existe", () => {
        // Issue #436: limpiar es idempotente
        expect(() => clearSessionHint()).not.toThrow();
        expect(document.cookie).not.toContain("session_hint=1");
    });
});
