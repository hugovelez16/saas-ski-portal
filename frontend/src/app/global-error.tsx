"use client";

import { useState } from "react";

import { createSupportReport } from "@/lib/api/v2/support";

type SendState = "idle" | "sending" | "sent" | "failed";

const SEND_LABEL: Record<SendState, string> = {
  idle: "",
  sending: "Enviando...",
  sent: "Reporte enviado",
  failed: "No se ha podido enviar el reporte",
};

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  const [sendState, setSendState] = useState<SendState>("idle");

  // Este boundary reemplaza el layout raiz: no usa shadcn ni el contexto de soporte.
  const sendToSupport = async () => {
    if (sendState === "sending" || sendState === "sent") return;
    setSendState("sending");
    try {
      await createSupportReport({
        type: "error",
        subject: "Error de la aplicacion",
        url: window.location.origin + window.location.pathname,
        technical_detail: { message: error.message.slice(0, 1000) },
      });
      setSendState("sent");
    } catch {
      setSendState("failed");
    }
  };

  return (
    <html lang="es">
      <body>
        <div style={{ padding: "2rem", textAlign: "center", fontFamily: "sans-serif" }}>
          <h2>Ha ocurrido un error inesperado</h2>
          <button
            type="button"
            onClick={() => reset()}
            style={{
              marginTop: "1rem",
              padding: "0.5rem 1rem",
              cursor: "pointer",
            }}
          >
            Reintentar
          </button>
          <button
            type="button"
            onClick={sendToSupport}
            disabled={sendState === "sending" || sendState === "sent"}
            style={{
              marginTop: "1rem",
              marginLeft: "0.5rem",
              padding: "0.5rem 1rem",
              cursor: "pointer",
            }}
          >
            Enviar a soporte
          </button>
          {sendState !== "idle" && (
            <p role="status" style={{ marginTop: "1rem" }}>
              {SEND_LABEL[sendState]}
            </p>
          )}
        </div>
      </body>
    </html>
  );
}
