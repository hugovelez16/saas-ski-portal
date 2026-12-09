"use client";

import { useEffect } from "react";

/** Registra el service worker de push (/sw.js) una vez, solo en contextos seguros. Sin UI. */
export function SwRegister(): null {
  useEffect(() => {
    if (typeof navigator === "undefined" || !("serviceWorker" in navigator) || !window.isSecureContext) {
      return;
    }
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => undefined);
  }, []);

  return null;
}
