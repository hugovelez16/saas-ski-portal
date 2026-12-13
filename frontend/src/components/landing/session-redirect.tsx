"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { homePathFor, useAuth } from "@/context/AuthContext";
import { AppSplash } from "@/components/app-splash";

/**
 * La landing es para visitantes. Si ya hay sesion (por ejemplo, un marcador al dominio),
 * lleva directamente a la pantalla de inicio del rol y tapa la landing con el splash mientras tanto.
 */
export function SessionRedirect() {
    const { user, loading } = useAuth();
    const router = useRouter();

    useEffect(() => {
        if (!loading && user) router.replace(homePathFor(user));
    }, [loading, user, router]);

    if (loading || !user) return null;
    return (
        <div className="fixed inset-0 z-[100]">
            <AppSplash />
        </div>
    );
}
