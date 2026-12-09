import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { AxiosError, AxiosHeaders, InternalAxiosRequestConfig } from "axios";
import api, { setSessionExpiredHandler } from "@/lib/api";

// Issue #349: ante un 401, el interceptor renueva el access token con POST /v2/auth/refresh-token
// y repite la peticion una sola vez. Si el refresh falla, se llama al manejador de sesion expirada.

const REFRESH_URL = "/v2/auth/refresh-token";
const EXCLUDED_URLS = [
  REFRESH_URL,
  "/v2/auth/token",
  "/v2/auth/logout",
  "/v2/auth/verify-2fa",
  "/v2/auth/dev-login",
];

const originalAdapter = api.defaults.adapter;

type Reply = { status: number; data?: unknown };
type Responder = (config: InternalAxiosRequestConfig) => Reply | Promise<Reply>;

let calls: Map<string, number>;
const count = (path: string) => calls.get(path) ?? 0;
const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

// Adaptador de prueba: responde por ruta (sin query) y cuenta las llamadas por ruta.
// Una ruta sin responder devuelve 200.
function routeAdapter(responders: Record<string, Responder>) {
  api.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
    const path = (config.url ?? "").split("?")[0];
    calls.set(path, count(path) + 1);
    const reply = responders[path] ? await responders[path](config) : { status: 200, data: {} };
    if (reply.status >= 400) {
      throw new AxiosError(
        `status ${reply.status}`,
        "ERR_BAD_RESPONSE",
        config,
        null,
        {
          status: reply.status,
          statusText: String(reply.status),
          data: reply.data ?? {},
          headers: {},
          config: { ...config, headers: new AxiosHeaders() },
        },
      );
    }
    return {
      data: reply.data ?? {},
      status: reply.status,
      statusText: "OK",
      headers: {},
      config,
      request: {},
    };
  };
}

describe("api interceptor: renovacion de sesion (issue #349)", () => {
  const onExpired = vi.fn();

  beforeEach(() => {
    calls = new Map();
    onExpired.mockReset();
    setSessionExpiredHandler(onExpired);
  });

  afterEach(() => {
    api.defaults.adapter = originalAdapter;
    setSessionExpiredHandler(null);
  });

  // #349 a) reintento unico tras renovar el token.
  it("ante un 401 renueva el token y repite la peticion una vez", async () => {
    routeAdapter({
      "/x": () => (count("/x") === 1 ? { status: 401 } : { status: 200, data: { ok: true } }),
      [REFRESH_URL]: () => ({ status: 200 }),
    });

    const response = await api.get("/x");

    expect(response.status).toBe(200);
    expect(response.data).toEqual({ ok: true });
    expect(count(REFRESH_URL)).toBe(1);
    expect(count("/x")).toBe(2);
    expect(onExpired).not.toHaveBeenCalled();
  });

  // #349 b) peticiones concurrentes comparten un unico refresh.
  it("3 peticiones concurrentes con 401 hacen un solo refresh y resuelven 200", async () => {
    let refreshed = false;
    routeAdapter({
      "/x": () => (refreshed ? { status: 200, data: { ok: true } } : { status: 401 }),
      [REFRESH_URL]: async () => {
        await sleep(20);
        refreshed = true;
        return { status: 200 };
      },
    });

    const responses = await Promise.all([api.get("/x"), api.get("/x"), api.get("/x")]);

    expect(responses.map((r) => r.status)).toEqual([200, 200, 200]);
    expect(count(REFRESH_URL)).toBe(1);
    expect(onExpired).not.toHaveBeenCalled();
  });

  // #349 c) si el refresh falla, la peticion se rechaza con su 401 y se cierra sesion.
  it("si el refresh falla rechaza con el 401 original y llama al manejador", async () => {
    routeAdapter({
      "/x": () => ({ status: 401 }),
      [REFRESH_URL]: () => ({ status: 401 }),
    });

    await expect(api.get("/x")).rejects.toMatchObject({ response: { status: 401 } });

    expect(count("/x")).toBe(1);
    expect(count(REFRESH_URL)).toBe(1);
    expect(onExpired).toHaveBeenCalledTimes(1);
  });

  // #349 c') error de red en el refresh: rechaza con el 401 original y no avisa al manejador.
  it("si el refresh falla por red rechaza con el 401 original y no llama al manejador", async () => {
    routeAdapter({
      "/x": () => ({ status: 401 }),
      [REFRESH_URL]: (config) => {
        throw new AxiosError("Network Error", "ERR_NETWORK", config);
      },
    });

    await expect(api.get("/x")).rejects.toMatchObject({ response: { status: 401 } });

    expect(count("/x")).toBe(1);
    expect(count(REFRESH_URL)).toBe(1);
    expect(onExpired).not.toHaveBeenCalled();
  });

  // #349 c'') refresh con 500: rechaza con el 401 original y no avisa al manejador.
  it("si el refresh responde 500 rechaza con el 401 original y no llama al manejador", async () => {
    routeAdapter({
      "/x": () => ({ status: 401 }),
      [REFRESH_URL]: () => ({ status: 500 }),
    });

    await expect(api.get("/x")).rejects.toMatchObject({ response: { status: 401 } });

    expect(count("/x")).toBe(1);
    expect(count(REFRESH_URL)).toBe(1);
    expect(onExpired).not.toHaveBeenCalled();
  });

  // #349 c''') refresh con 403 (sesion suplantada o revocada): avisa al manejador.
  it("si el refresh responde 403 rechaza con el 401 original y llama al manejador", async () => {
    routeAdapter({
      "/x": () => ({ status: 401 }),
      [REFRESH_URL]: () => ({ status: 403 }),
    });

    await expect(api.get("/x")).rejects.toMatchObject({ response: { status: 401 } });

    expect(count("/x")).toBe(1);
    expect(count(REFRESH_URL)).toBe(1);
    expect(onExpired).toHaveBeenCalledTimes(1);
  });

  // #349 c) con concurrencia, el refresh fallido tambien se hace una sola vez.
  it("con 2 peticiones concurrentes y refresh fallido, hace un solo refresh", async () => {
    routeAdapter({
      "/x": () => ({ status: 401 }),
      [REFRESH_URL]: async () => {
        await sleep(20);
        return { status: 401 };
      },
    });

    const results = await Promise.allSettled([api.get("/x"), api.get("/x")]);

    expect(results.map((r) => r.status)).toEqual(["rejected", "rejected"]);
    expect(count(REFRESH_URL)).toBe(1);
    expect(onExpired).toHaveBeenCalled();
  });

  // #349 d) sin bucle: un reintento que vuelve a dar 401 no lanza otro refresh.
  it("si el reintento vuelve a dar 401 no hay segundo refresh y se cierra sesion", async () => {
    routeAdapter({
      "/x": () => ({ status: 401 }),
      [REFRESH_URL]: () => ({ status: 200 }),
    });

    await expect(api.get("/x")).rejects.toMatchObject({ response: { status: 401 } });

    expect(count("/x")).toBe(2);
    expect(count(REFRESH_URL)).toBe(1);
    expect(onExpired).toHaveBeenCalledTimes(1);
  });

  // #349 e) las rutas de autenticacion excluidas no lanzan refresh.
  it.each(EXCLUDED_URLS)("un 401 en %s rechaza sin lanzar refresh", async (path) => {
    routeAdapter({ [path]: () => ({ status: 401 }) });

    await expect(api.post(path, {})).rejects.toMatchObject({ response: { status: 401 } });

    expect(count(path)).toBe(1);
    expect(count(REFRESH_URL)).toBe(path === REFRESH_URL ? 1 : 0);
  });

  // #349 f) meta.skipSessionExpired evita el manejador aunque el refresh falle.
  it("con meta.skipSessionExpired rechaza y no llama al manejador si el refresh falla", async () => {
    routeAdapter({
      "/x": () => ({ status: 401 }),
      [REFRESH_URL]: () => ({ status: 401 }),
    });

    await expect(
      api.get("/x", { meta: { skipSessionExpired: true } }),
    ).rejects.toMatchObject({ response: { status: 401 } });

    expect(count(REFRESH_URL)).toBe(1);
    expect(onExpired).not.toHaveBeenCalled();
  });

  // #349 g) solo el 401 dispara el refresh: 403 y 500 no.
  it.each([403, 500])("un %i no lanza refresh", async (status) => {
    routeAdapter({
      "/x": () => ({ status }),
      [REFRESH_URL]: () => ({ status: 200 }),
    });

    await expect(api.get("/x")).rejects.toMatchObject({ response: { status } });

    expect(count(REFRESH_URL)).toBe(0);
    expect(count("/x")).toBe(1);
  });
});
