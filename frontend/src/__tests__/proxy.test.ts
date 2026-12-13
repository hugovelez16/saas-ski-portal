import { describe, it, expect } from "vitest";
import { NextRequest } from "next/server";
import { config, proxy } from "@/proxy";

const request = (url: string, cookie?: string) =>
    new NextRequest(url, cookie ? { headers: { cookie } } : undefined);

describe("proxy de pista de sesion (issue #436)", () => {
    it("solo se aplica a la raiz", () => {
        // Issue #436: el matcher acota el proxy a "/" para no tocar el resto de rutas
        expect(config.matcher).toBe("/");
    });

    it("con session_hint=1 en / redirige a /home con 307", () => {
        // Issue #436: visitante con pista de sesion va a la ruta puente
        const response = proxy(request("http://localhost/", "session_hint=1"));

        expect(response.status).toBe(307);
        expect(response.headers.get("location")).toMatch(/\/home$/);
    });

    it("sin cookie deja pasar la peticion sin redirigir", () => {
        // Issue #436: sin pista la landing se sirve tal cual
        const response = proxy(request("http://localhost/"));

        expect(response.headers.get("location")).toBeNull();
        expect(response.headers.get("x-middleware-next")).toBe("1");
    });

    it.each(["0", "true", "2"])("con session_hint=%s no redirige", (value) => {
        // Issue #436: solo el valor exacto 1 activa la redireccion
        const response = proxy(request("http://localhost/", `session_hint=${value}`));

        expect(response.headers.get("location")).toBeNull();
        expect(response.headers.get("x-middleware-next")).toBe("1");
    });

    it("en otra ruta como /login no redirige aunque haya pista", () => {
        // Issue #436: la pista solo actua en la raiz
        const response = proxy(request("http://localhost/login", "session_hint=1"));

        expect(response.headers.get("location")).toBeNull();
    });
});
