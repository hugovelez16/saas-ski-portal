// Service worker de la PWA. Gestiona los avisos push (push y notificationclick) y una pagina
// de respaldo /offline para las navegaciones sin red (#764). Lo registra components/push/sw-register.tsx.

const CACHE_NAME = "ski-portal-offline-v1";
const RUTA_OFFLINE = "/offline";

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(guardarOffline());
});

// Guarda /offline en el cache. Se quitan los <script>: la copia es HTML estatico, sin hidratar
// ni depender de chunks. Un fallo no debe impedir la instalacion.
async function guardarOffline() {
  try {
    const res = await self.fetch(RUTA_OFFLINE, { cache: "reload", credentials: "omit" });
    if (!res.ok) return;
    const html = (await res.text()).replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, "");
    const cache = await self.caches.open(CACHE_NAME);
    await cache.put(
      RUTA_OFFLINE,
      new Response(html, { headers: { "content-type": "text/html; charset=utf-8" } }),
    );
  } catch (error) {
    // Sin /offline en cache, las navegaciones sin red fallan como antes.
  }
}

// Borra los caches de la app distintos del actual y reclama los clientes abiertos.
self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const claves = await self.caches.keys();
      await Promise.all(
        claves
          .filter((clave) => clave.startsWith("ski-portal-") && clave !== CACHE_NAME)
          .map((clave) => self.caches.delete(clave)),
      );
      await self.clients.claim();
    })(),
  );
});

// Solo navegaciones: si la red falla, se sirve /offline del cache.
self.addEventListener("fetch", (event) => {
  if (event.request.mode !== "navigate") return;
  event.respondWith(
    self.fetch(event.request).catch(async () => {
      const cache = await self.caches.open(CACHE_NAME);
      return (await cache.match(RUTA_OFFLINE)) || Response.error();
    }),
  );
});

// Push (F1). El payload llega como JSON {title, body, url} (url tambien admite data.url).
self.addEventListener("push", (event) => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch (error) {
    payload = {};
  }
  const url = urlInterna(payload.url ?? (payload.data && payload.data.url));
  const title = payload.title || "Ski Portal";
  event.waitUntil(
    self.registration.showNotification(title, {
      body: payload.body || "",
      icon: "/icon-192.png",
      data: { url },
    }),
  );
});

// Devuelve la ruta solo si es relativa al propio origen; cualquier otra cosa cae en "/".
// Se descartan "//host" y "/\host" (los navegadores los leen como protocol-relative)
// y los valores con tabulador o salto de linea (el navegador los elimina de la URL).
function urlInterna(valor) {
  if (typeof valor !== "string") return "/";
  if (!valor.startsWith("/")) return "/";
  if (valor.startsWith("//") || valor.startsWith("/\\")) return "/";
  if (/[\t\r\n]/.test(valor)) return "/";
  return valor;
}

async function abrirVentana(url) {
  if (typeof self.clients.matchAll === "function") {
    const ventanas = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    const existente = ventanas.find((ventana) => typeof ventana.focus === "function");
    if (existente) {
      if (typeof existente.navigate === "function") {
        await existente.navigate(url).catch(() => {});
      }
      return existente.focus();
    }
  }
  return self.clients.openWindow(url);
}

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = urlInterna(event.notification.data && event.notification.data.url);
  event.waitUntil(abrirVentana(url));
});
