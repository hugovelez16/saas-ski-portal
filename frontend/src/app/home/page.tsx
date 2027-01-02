"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { homePathFor, useAuth } from "@/context/AuthContext";
import { AppSplash } from "@/components/app-splash";
import { clearSessionHint } from "@/lib/session-hint";

// Ruta puente: decide el destino segun la sesion y muestra el splash mientras tanto.
export default function HomePage() {
    const { user, loading } = useAuth();
    const router = useRouter();

    useEffect(() => {
        if (loading) return;
        if (user) {
            router.replace(homePathFor(user));
        } else {
            // Pista caducada: se borra para no repetir el rebote a /home.
            clearSessionHint();
            router.replace("/");
        }
    }, [loading, user, router]);

    return <AppSplash className="pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]" />;
}
