// Service worker minimo de la PWA (F0). Sin cache ni interceptacion de red.
// La logica de notificaciones push (listeners push y notificationclick) llega en F1.

self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});
