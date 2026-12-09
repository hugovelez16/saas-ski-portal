"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Building2, Ghost, HelpCircle, LifeBuoy, LogOut, Scale, Sparkles, User, type LucideIcon } from "lucide-react";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { useAuth } from "@/context/AuthContext";
import { getMyCompanies } from "@/lib/api/companies";
import { ScopeSelectionDialog } from "@/components/auth/scope-selection-dialog";
import { useSupportReport } from "@/components/support/support-report-context";
import { useTutorial } from "@/components/help/tutorial";

// Issue #301: hoja "Más" del shell movil con las entradas que no caben en la barra.
export interface MoreSheetItem {
    href: string;
    label: string;
    icon: LucideIcon;
}

interface MoreSheetProps {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    items: MoreSheetItem[];
}

const rowClass =
    "flex min-h-11 w-full items-center gap-3 rounded-md px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-100";

export function MoreSheet({ open, onOpenChange, items }: MoreSheetProps) {
    const { user, logout, stopImpersonation } = useAuth();
    const { openSupportReport } = useSupportReport();
    const { start } = useTutorial();
    const [isScopeDialogOpen, setIsScopeDialogOpen] = useState(false);

    const { data: companies = [] } = useQuery({
        queryKey: ["myCompanies"],
        queryFn: getMyCompanies,
        enabled: !!user,
    });
    const activeCompany = companies.find((c) => c.id === user?.activeCompanyId);
    const roleLabel =
        user?.isPlatformAdmin && !user?.activeRole
            ? "Administrador"
            : user?.activeRole === "manager"
              ? "Manager"
              : "Trabajador";

    const close = () => onOpenChange(false);

    return (
        <>
            <Sheet open={open} onOpenChange={onOpenChange}>
                <SheetContent side="bottom" className="max-h-[85vh] overflow-y-auto pb-[calc(1.5rem+env(safe-area-inset-bottom))]">
                    <SheetHeader>
                        <SheetTitle>Más</SheetTitle>
                    </SheetHeader>
                    <div className="mt-2 flex flex-col gap-1">
                        <Link href="/profile" onClick={close} className={rowClass}>
                            <User className="h-5 w-5 shrink-0" aria-hidden="true" />
                            <span>Perfil</span>
                        </Link>

                        {items.map((item) => {
                            const Icon = item.icon;
                            return (
                                <Link key={item.href} href={item.href} onClick={close} className={rowClass}>
                                    <Icon className="h-5 w-5 shrink-0" aria-hidden="true" />
                                    <span>{item.label}</span>
                                </Link>
                            );
                        })}

                        <Link href="/help" onClick={close} className={rowClass}>
                            <HelpCircle className="h-5 w-5 shrink-0" aria-hidden="true" />
                            <span>Ayuda</span>
                        </Link>

                        <button
                            type="button"
                            className={rowClass}
                            onClick={() => {
                                close();
                                // Tras cerrar la hoja, Radix devuelve el foco al disparador; el tutorial se abre despues.
                                setTimeout(start, 0);
                            }}
                        >
                            <Sparkles className="h-5 w-5 shrink-0" aria-hidden="true" />
                            <span>Asistente</span>
                        </button>

                        <button
                            type="button"
                            className={rowClass}
                            onClick={() => {
                                close();
                                setIsScopeDialogOpen(true);
                            }}
                        >
                            <Building2 className="h-5 w-5 shrink-0 text-indigo-600" aria-hidden="true" />
                            <div className="flex min-w-0 flex-1 flex-col items-start">
                                <span>Cambiar contexto</span>
                                <span className="w-full truncate text-[10px] uppercase tracking-tighter text-slate-500">
                                    {activeCompany ? `${activeCompany.name} • ` : ""}
                                    {roleLabel}
                                </span>
                            </div>
                        </button>

                        {user?.isImpersonated && (
                            <button
                                type="button"
                                className={`${rowClass} bg-amber-50 text-amber-700 hover:bg-amber-100`}
                                onClick={() => {
                                    close();
                                    stopImpersonation();
                                }}
                            >
                                <Ghost className="h-5 w-5 shrink-0" aria-hidden="true" />
                                <span>Finalizar simulación</span>
                            </button>
                        )}

                        <button
                            type="button"
                            className={rowClass}
                            onClick={() => {
                                close();
                                openSupportReport();
                            }}
                        >
                            <LifeBuoy className="h-5 w-5 shrink-0" aria-hidden="true" />
                            <span>Soporte</span>
                        </button>

                        <Link href="/aviso-legal" onClick={close} className={rowClass}>
                            <Scale className="h-5 w-5 shrink-0" aria-hidden="true" />
                            <span>Información legal</span>
                        </Link>

                        <button
                            type="button"
                            className={`${rowClass} text-red-600 hover:bg-red-50`}
                            onClick={() => {
                                close();
                                logout();
                            }}
                        >
                            <LogOut className="h-5 w-5 shrink-0" aria-hidden="true" />
                            <span>Cerrar sesión</span>
                        </button>
                    </div>
                </SheetContent>
            </Sheet>
            <ScopeSelectionDialog open={isScopeDialogOpen} onOpenChange={setIsScopeDialogOpen} />
        </>
    );
}
