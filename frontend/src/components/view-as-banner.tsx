"use client";

import { Eye } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";

/**
 * Aviso de suplantacion: sesion de solo lectura como otro usuario.
 * "Finalizar suplantación" devuelve la sesion del administrador.
 */
export function ViewAsBanner() {
    const { user, stopImpersonation } = useAuth();

    if (!user?.isImpersonated) return null;

    return (
        <div
            role="status"
            className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-300 bg-amber-100 px-4 py-2 text-sm text-amber-900"
        >
            <span className="flex items-center gap-2 font-medium" data-sensitive>
                <Eye className="h-4 w-4 shrink-0" />
                Suplantando a {user.firstName || user.email} (solo lectura)
            </span>
            <Button
                size="sm"
                variant="outline"
                className="border-amber-400 bg-white text-amber-900 hover:bg-amber-50"
                onClick={() => stopImpersonation?.()}
            >
                Finalizar suplantación
            </Button>
        </div>
    );
}
