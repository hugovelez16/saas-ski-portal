import { AuthProvider } from "@/context/AuthContext";
import "./globals.css";
import type { Metadata, Viewport } from 'next';
import { Providers } from "@/components/providers";
import { ViewTransitions } from "next-view-transitions";
import { NavDirectionTracker } from "@/components/nav-direction-tracker";

export const dynamic = 'force-dynamic';

export const metadata: Metadata = {
  title: "Vesotel Jornadas",
  description: "Gestión de Jornadas de Esquí",
  appleWebApp: {
    title: "Vesotel",
    capable: true,
    statusBarStyle: "default",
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
  themeColor: "#002845",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="es">
      <body>
        {/* Issue #645: transiciones de ruta tipo app en movil (ver globals.css) */}
        <ViewTransitions>
          <NavDirectionTracker />
          <Providers>
            <AuthProvider>
              {children}
            </AuthProvider>
          </Providers>
        </ViewTransitions>
      </body>
    </html>
  );
}
