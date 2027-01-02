import { describe, it, expect, vi, beforeEach } from "vitest";
import { readFileSync } from "node:fs";
import path from "node:path";

// #764: el service worker guarda /offline al instalarse (sin scripts) y sirve esa pagina
// cuando una navegacion falla. sw.js es un script clasico: se evalua con un `self` simulado
// que captura los listeners, fetch y caches.

type Listener = (event: any) => void;

const SW_PATH = path.resolve(__dirname, "../../../public/sw.js");
const CACHE_ACTUAL = "ski-portal-offline-v1";
const RUTA_OFFLINE = "/offline";

const HTML_ORIGINAL = `<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Sin conexión</title><script>window.__inicio = 1;</script></head><body><main><h1>Sin conexión</h1><p>Vuelve a conectarte para continuar.</p></main><script src="/_next/static/chunk.js" async></script><script type="module">
  console.log("arranque");
</script></body></html>`;

type Store = Map<string, Map<string, Response>>;

function clave(request: unknown): string {
  if (typeof request === "string") return request;
  const url = (request as { url?: string }).url ?? "";
  return new URL(url, "http://localhost").pathname;
}

function createCaches(store: Store) {
  const cacheFor = (name: string) => {
    const entradas = store.get(name) ?? new Map<string, Response>();
    store.set(name, entradas);
    return {
      put: vi.fn(async (request: unknown, response: Response) => {
        entradas.set(clave(request), response);
      }),
      match: vi.fn(async (request: unknown) => entradas.get(clave(request))),
    };
  };
  return {
    open: vi.fn(async (name: string) => cacheFor(name)),
    keys: vi.fn(async () => [...store.keys()]),
    delete: vi.fn(async (name: string) => store.delete(name)),
    match: vi.fn(async (request: unknown) => {
      for (const entradas of store.values()) {
        const found = entradas.get(clave(request));
        if (found) return found;
      }
      return undefined;
    }),
  };
}

interface LoadedWorker {
  listeners: Record<string, Listener[]>;
  fetch: ReturnType<typeof vi.fn>;
  skipWaiting: ReturnType<typeof vi.fn>;
  claim: ReturnType<typeof vi.fn>;
  store: Store;
}

function loadServiceWorker(store: Store): LoadedWorker {
  const listeners: Record<string, Listener[]> = {};
  const fetch = vi.fn();
  const skipWaiting = vi.fn();
  const claim = vi.fn().mockResolvedValue(undefined);
  const fakeSelf = {
    addEventListener: (type: string, fn: Listener) => {
      (listeners[type] ??= []).push(fn);
    },
    skipWaiting,
    fetch,
    caches: createCaches(store),
    clients: { claim, openWindow: vi.fn() },
  };
  const source = readFileSync(SW_PATH, "utf8");
  new Function("self", source)(fakeSelf);
  return { listeners, fetch, skipWaiting, claim, store };
}

// Dispara los listeners y devuelve las promesas de waitUntil y de respondWith.
async function dispatch(worker: LoadedWorker, type: string, event: Record<string, unknown>) {
  const waits: Promise<unknown>[] = [];
  let respondida: Promise<unknown> | undefined;
  const fullEvent = {
    ...event,
    waitUntil: (p: Promise<unknown>) => {
      waits.push(Promise.resolve(p));
    },
    respondWith: (p: Promise<unknown>) => {
      respondida = Promise.resolve(p);
    },
  };
  for (const fn of worker.listeners[type] ?? []) {
    fn(fullEvent);
  }
  await Promise.all(waits);
  return { respondida, waits };
}

function htmlResponse(html: string, status = 200) {
  return new Response(html, {
    status,
    headers: { "content-type": "text/html; charset=utf-8" },
  });
}

function navegacion(mode: string) {
  return { mode, url: "http://localhost/dashboard", method: "GET" };
}

let store: Store;

beforeEach(() => {
  store = new Map();
});

describe("service worker: instalacion con pagina offline (#764)", () => {
  it("descarga /offline sin cache de HTTP ni credenciales", async () => {
    const worker = loadServiceWorker(store);
    worker.fetch.mockResolvedValue(htmlResponse(HTML_ORIGINAL));

    await dispatch(worker, "install", {});

    expect(worker.fetch).toHaveBeenCalledWith(RUTA_OFFLINE, { cache: "reload", credentials: "omit" });
  });

  it("guarda en el cache actual una copia del HTML sin etiquetas script y con el resto intacto", async () => {
    const worker = loadServiceWorker(store);
    worker.fetch.mockResolvedValue(htmlResponse(HTML_ORIGINAL));

    await dispatch(worker, "install", {});

    const guardada = store.get(CACHE_ACTUAL)?.get(RUTA_OFFLINE);
    expect(guardada).toBeDefined();
    const html = await guardada!.text();
    expect(html).not.toMatch(/<script/i);
    expect(html).toContain("<h1>Sin conexión</h1>");
    expect(html).toContain("<p>Vuelve a conectarte para continuar.</p>");
    expect(html).toContain("<title>Sin conexión</title>");
    expect(guardada!.headers.get("content-type")).toContain("text/html");
  });

  it("no guarda nada si la respuesta no es ok", async () => {
    const worker = loadServiceWorker(store);
    worker.fetch.mockResolvedValue(htmlResponse("<h1>error</h1>", 503));

    await dispatch(worker, "install", {});

    expect(store.get(CACHE_ACTUAL)?.has(RUTA_OFFLINE) ?? false).toBe(false);
  });

  it("si fetch rechaza, la instalacion resuelve sin guardar nada", async () => {
    const worker = loadServiceWorker(store);
    worker.fetch.mockRejectedValue(new TypeError("Failed to fetch"));

    const { waits } = await dispatch(worker, "install", {});

    await expect(Promise.all(waits)).resolves.toBeDefined();
    expect(store.get(CACHE_ACTUAL)?.has(RUTA_OFFLINE) ?? false).toBe(false);
  });

  it("llama a skipWaiting durante la instalacion", async () => {
    const worker = loadServiceWorker(store);
    worker.fetch.mockRejectedValue(new TypeError("Failed to fetch"));

    await dispatch(worker, "install", {});

    expect(worker.skipWaiting).toHaveBeenCalled();
  });
});

describe("service worker: activacion y limpieza de caches (#764)", () => {
  it("borra los caches ski-portal- distintos del actual y conserva los demas", async () => {
    store.set("ski-portal-offline-v0", new Map());
    store.set(CACHE_ACTUAL, new Map());
    store.set("otra-app-cache", new Map());
    const worker = loadServiceWorker(store);

    await dispatch(worker, "activate", {});

    expect(store.has("ski-portal-offline-v0")).toBe(false);
    expect(store.has(CACHE_ACTUAL)).toBe(true);
    expect(store.has("otra-app-cache")).toBe(true);
  });

  it("reclama los clientes al activarse", async () => {
    const worker = loadServiceWorker(store);

    await dispatch(worker, "activate", {});

    expect(worker.claim).toHaveBeenCalled();
  });
});

describe("service worker: interceptacion de navegaciones (#764)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("una navegacion usa la respuesta de red cuando responde", async () => {
    const worker = loadServiceWorker(store);
    const request = navegacion("navigate");
    const red = htmlResponse("<h1>Panel</h1>");
    worker.fetch.mockResolvedValue(red);

    const { respondida } = await dispatch(worker, "fetch", { request });

    expect(respondida).toBeDefined();
    await expect(respondida).resolves.toBe(red);
    expect(worker.fetch).toHaveBeenCalledWith(request);
  });

  it("una navegacion con HTTP 500 se devuelve tal cual sin usar la pagina offline", async () => {
    store.set(CACHE_ACTUAL, new Map([[RUTA_OFFLINE, htmlResponse("<h1>Sin conexión</h1>")]]));
    const worker = loadServiceWorker(store);
    const request = navegacion("navigate");
    const error500 = htmlResponse("<h1>Fallo</h1>", 500);
    worker.fetch.mockResolvedValue(error500);

    const { respondida } = await dispatch(worker, "fetch", { request });

    await expect(respondida).resolves.toBe(error500);
  });

  it("si la navegacion falla en red sirve /offline del cache", async () => {
    store.set(CACHE_ACTUAL, new Map([[RUTA_OFFLINE, htmlResponse("<h1>Sin conexión</h1>")]]));
    const worker = loadServiceWorker(store);
    const request = navegacion("navigate");
    worker.fetch.mockRejectedValue(new TypeError("Failed to fetch"));

    const { respondida } = await dispatch(worker, "fetch", { request });

    const respuesta = (await respondida) as Response;
    expect(respuesta.status).toBe(200);
    expect(await respuesta.text()).toContain("Sin conexión");
  });

  it("si la navegacion falla y no hay /offline en cache devuelve Response.error()", async () => {
    const worker = loadServiceWorker(store);
    const request = navegacion("navigate");
    worker.fetch.mockRejectedValue(new TypeError("Failed to fetch"));

    const { respondida } = await dispatch(worker, "fetch", { request });

    const respuesta = (await respondida) as Response;
    expect(respuesta.type).toBe("error");
  });

  it.each(["cors", "no-cors", "same-origin", "websocket"])(
    "una peticion con mode %s no se intercepta",
    async (mode) => {
      const worker = loadServiceWorker(store);

      const { respondida } = await dispatch(worker, "fetch", { request: navegacion(mode) });

      expect(respondida).toBeUndefined();
      expect(worker.fetch).not.toHaveBeenCalled();
    },
  );
});
