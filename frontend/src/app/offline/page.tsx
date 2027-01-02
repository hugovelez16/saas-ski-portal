import type { Metadata } from "next";

// #764: pagina de respaldo que el service worker guarda y sirve cuando una navegacion falla sin red.
// Es estatica y sin JS: sus estilos van en linea porque sin conexion no hay hoja CSS que cargar.
export const metadata: Metadata = {
  title: "Sin conexión",
};

export default function OfflinePage() {
  return (
    <main
      style={{
        minHeight: "100vh",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        gap: "12px",
        padding: "24px",
        textAlign: "center",
        fontFamily: "system-ui, -apple-system, Segoe UI, Roboto, sans-serif",
        color: "#0f172a",
        backgroundColor: "#f8fafc",
      }}
    >
      <h1 style={{ fontSize: "1.5rem", fontWeight: 700, margin: 0 }}>Sin conexión</h1>
      <p style={{ margin: 0, color: "#475569" }}>
        Comprueba tu conexión a internet e inténtalo de nuevo.
      </p>
      {/* Recarga la URL actual; sin JS no hace falta un manejador. */}
      <a href="" style={{ color: "#4f46e5", fontWeight: 600 }}>
        Reintentar
      </a>
    </main>
  );
}
