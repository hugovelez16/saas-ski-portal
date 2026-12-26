"use client";

import Link from "next/link";
import { useAuth } from "@/context/AuthContext";
import { HelpButton } from "@/components/help/help-button";

// Issue #301: cabecera compacta del shell movil.
// Issue #559: el boton de ayuda vive en la cabecera, entre el titulo y el perfil.
export function MobileHeader({ title }: { title: string }) {
    const { user } = useAuth();
    const initial = user?.firstName?.[0]?.toUpperCase() ?? "";

    return (
        <header className="sticky top-0 z-40 shrink-0 bg-slate-900 pt-[env(safe-area-inset-top)] text-slate-50 shadow-md">
            <div className="flex h-14 items-center justify-between gap-3 px-4">
                <h1 className="min-w-0 flex-1 truncate text-lg font-semibold">{title}</h1>
                <HelpButton />
                <Link
                    href="/profile"
                    aria-label="Perfil"
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-slate-700 text-sm font-bold text-slate-50"
                >
                    <span data-sensitive>{initial}</span>
                </Link>
            </div>
        </header>
    );
}
