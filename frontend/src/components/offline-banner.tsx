"use client";

import { useSyncExternalStore } from "react";

// Sin suscripcion de cambios de conexion, el servidor asume que hay conexion (no pinta nada en SSR).
function suscribir(notificar: () => void): () => void {
  window.addEventListener("online", notificar);
  window.addEventListener("offline", notificar);
  return () => {
    window.removeEventListener("online", notificar);
    window.removeEventListener("offline", notificar);
  };
}

function estaConectado(): boolean {
  return navigator.onLine;
}

/**
 * Aviso discreto mientras el navegador no tiene conexion (#764). Con conexion no pinta nada.
 */
export function OfflineBanner() {
  const conectado = useSyncExternalStore(suscribir, estaConectado, () => true);

  if (conectado) return null;

  return (
    <div
      role="status"
      className="bg-amber-100 text-amber-900 text-center text-sm py-1.5 px-4 shrink-0 print:hidden"
    >
      Sin conexión
    </div>
  );
}
