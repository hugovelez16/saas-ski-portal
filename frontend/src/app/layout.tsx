import { AuthProvider } from "@/context/AuthContext";
import "./globals.css";
import type { Metadata, Viewport } from 'next';
import { Providers } from "@/components/providers";
import { PreventZoomGestures } from "@/components/prevent-zoom-gestures";

export const dynamic = 'force-dynamic';

export const metadata: Metadata = {
  title: "Vesotel Jornadas",
  description: "Gestión de Jornadas de Esquí",
  appleWebApp: {
    title: "Vesotel",
    capable: true,
    // #768: black, no black-translucent; las pantallas claras dejarian el texto blanco de la barra invisible.
    statusBarStyle: "black",
  },
  icons: {
    icon: "/logo.webp",
    apple: "/apple-icon.png",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  maximumScale: 1,
  userScalable: false,
  themeColor: "#0f172a",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="es">
      <body>
        <PreventZoomGestures />
        <Providers>
          <AuthProvider>
            {children}
          </AuthProvider>
        </Providers>
      </body>
    </html>
  );
}
