import type { MetadataRoute } from "next";

// Issue #95: manifiesto web de la PWA (instalacion en pantalla de inicio).
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Vesotel Jornadas",
    short_name: "Vesotel",
    description: "Gestión de Jornadas de Esquí",
    start_url: "/",
    scope: "/",
    display: "standalone",
    theme_color: "#002845",
    background_color: "#ffffff",
    lang: "es",
    icons: [
      {
        src: "/icon-192.png",
        sizes: "192x192",
        type: "image/png",
      },
      {
        src: "/icon-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "any",
      },
      {
        src: "/icon-512-maskable.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
  };
}
