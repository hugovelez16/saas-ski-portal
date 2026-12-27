"use client";

import { TransitionLink } from "@/components/transition-link";
import { useAuth } from "@/context/AuthContext";
import { HelpButton } from "@/components/help/help-button";
import { BackButton } from "@/components/mobile/back-button";
import { cn } from "@/lib/utils";

// Issue #301: cabecera compacta del shell movil.
// Issue #559: el boton de ayuda vive en la cabecera, entre el titulo y el perfil.
// Issue #532: con backHref se muestra "Volver" a la izquierda del titulo.
export function MobileHeader({ title, backHref }: { title: string; backHref?: string }) {
    const { user } = useAuth();
    const initial = user?.firstName?.[0]?.toUpperCase() ?? "";

    return (
        <header className="sticky top-0 z-40 shrink-0 bg-slate-900 pt-[env(safe-area-inset-top)] text-slate-50 shadow-md">
            <div className={cn("flex h-14 items-center justify-between px-4", backHref ? "gap-1" : "gap-3")}>
                {backHref && (
                    <BackButton fallbackHref={backHref} className="-ml-2 shrink-0 text-slate-50 hover:bg-slate-800" />
                )}
                <h1 className="min-w-0 flex-1 truncate text-lg font-semibold">{title}</h1>
                <HelpButton />
                <TransitionLink
                    href="/profile"
                    aria-label="Perfil"
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-slate-700 text-sm font-bold text-slate-50"
                >
                    <span data-sensitive>{initial}</span>
                </TransitionLink>
            </div>
        </header>
    );
}
