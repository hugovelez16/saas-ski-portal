// Service worker de la PWA. Sin cache ni interceptacion de red; gestiona los avisos push
// (push y notificationclick). Lo registra components/push/sw-register.tsx.

self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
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
