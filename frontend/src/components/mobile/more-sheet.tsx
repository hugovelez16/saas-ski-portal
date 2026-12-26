"use client";

import { useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Building2, Ghost, HelpCircle, LifeBuoy, LogOut, MessageCircle, Scale, Smartphone, Sparkles, User, type LucideIcon } from "lucide-react";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { useAuth } from "@/context/AuthContext";
import { getMyCompanies } from "@/lib/api/companies";
import { useSupportWhatsAppUrl } from "@/hooks/use-support-whatsapp-url";
import { ScopeSelectionDialog } from "@/components/auth/scope-selection-dialog";
import { useSupportReport } from "@/components/support/support-report-context";
import { useTutorial } from "@/components/help/tutorial";
import { INSTALL_IPHONE_STEP_ID, resolveIphoneInstallVariant, type IphoneInstallVariant } from "@/lib/help";
import { detectPushEnvironment } from "@/lib/push-platform";
import { cn } from "@/lib/utils";

// Issue #301: hoja "Más" del shell movil con las entradas que no caben en la barra.
// Issue #327: las entradas se agrupan en Secciones, Cuenta, Ayuda y Sesión.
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

const groupClass = "flex flex-col gap-1";

const separatedGroupClass = `${groupClass} mt-2 border-t border-slate-200 pt-2`;

function GroupHeading({ children }: { children: string }) {
    return (
        <p aria-hidden="true" className="px-3 pb-1 text-xs font-medium uppercase tracking-wide text-slate-500">
            {children}
        </p>
    );
}

const subscribeNoop = () => () => {};
const getServerInstallVariant = (): IphoneInstallVariant | null => null;
const getClientInstallVariant = (): IphoneInstallVariant | null =>
    resolveIphoneInstallVariant(detectPushEnvironment());

export function MoreSheet({ open, onOpenChange, items }: MoreSheetProps) {
    const { user, logout, stopImpersonation } = useAuth();
    const { openSupportReport } = useSupportReport();
    const { start, startAtStep } = useTutorial();
    const installVariant = useSyncExternalStore(
        subscribeNoop,
        getClientInstallVariant,
        getServerInstallVariant,
    );
    const showInstallButton = installVariant !== null;
    const whatsAppUrl = useSupportWhatsAppUrl();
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
                        <SheetDescription className="sr-only">
                            Opciones de navegación, cuenta, ayuda y sesión
                        </SheetDescription>
                    </SheetHeader>
                    <div className="mt-2 flex flex-col">
                        {items.length > 0 && (
                            <div role="group" aria-label="Secciones" className={groupClass}>
                                <GroupHeading>Secciones</GroupHeading>
                                {items.map((item) => {
                                    const Icon = item.icon;
                                    return (
                                        <Link key={item.href} href={item.href} onClick={close} className={rowClass}>
                                            <Icon className="h-5 w-5 shrink-0" aria-hidden="true" />
                                            <span>{item.label}</span>
                                        </Link>
                                    );
                                })}
                            </div>
                        )}

                        <div role="group" aria-label="Cuenta" className={items.length > 0 ? separatedGroupClass : groupClass}>
                            <GroupHeading>Cuenta</GroupHeading>
                            <Link href="/profile" onClick={close} className={rowClass}>
                                <User className="h-5 w-5 shrink-0" aria-hidden="true" />
                                <span>Perfil</span>
                            </Link>

                            <button
                                type="button"
                                aria-label="Cambiar contexto"
                                aria-describedby="more-sheet-scope-context"
                                className={rowClass}
                                onClick={() => {
                                    close();
                                    setIsScopeDialogOpen(true);
                                }}
                            >
                                <Building2 className="h-5 w-5 shrink-0 text-slate-700" aria-hidden="true" />
                                <div className="flex min-w-0 flex-1 flex-col items-start">
                                    <span>Cambiar contexto</span>
                                    <span
                                        id="more-sheet-scope-context"
                                        className="w-full truncate text-[10px] uppercase tracking-tighter text-slate-500"
                                    >
                                        {activeCompany ? <span data-sensitive>{activeCompany.name} • </span> : ""}
                                        {roleLabel}
                                    </span>
                                </div>
                            </button>

                            {user?.isImpersonated && (
                                <button
                                    type="button"
                                    className={cn(rowClass, "bg-amber-50 text-amber-700 hover:bg-amber-100")}
                                    onClick={() => {
                                        close();
                                        stopImpersonation();
                                    }}
                                >
                                    <Ghost className="h-5 w-5 shrink-0" aria-hidden="true" />
                                    <span>Finalizar simulación</span>
                                </button>
                            )}
                        </div>

                        <div role="group" aria-label="Ayuda" className={separatedGroupClass}>
                            <GroupHeading>Ayuda</GroupHeading>
                            <button
                                type="button"
                                className={rowClass}
                                onClick={() => {
                                    close();
                                    // Tras cerrar la hoja, Radix devuelve el foco al disparador; el tutorial se abre despues.
                                    setTimeout(start, 0);
                                }}
                            >
                                <HelpCircle className="h-5 w-5 shrink-0" aria-hidden="true" />
                                <span>Ayuda</span>
                            </button>

                            {showInstallButton && (
                                <button
                                    type="button"
                                    className={rowClass}
                                    onClick={() => {
                                        close();
                                        // Tras cerrar la hoja, Radix devuelve el foco al disparador; el tutorial se abre despues.
                                        setTimeout(() => startAtStep(INSTALL_IPHONE_STEP_ID), 0);
                                    }}
                                >
                                    <Smartphone className="h-5 w-5 shrink-0" aria-hidden="true" />
                                    <span>Instalar en iPhone</span>
                                </button>
                            )}

                            <Link href="/help" onClick={close} className={rowClass}>
                                <Sparkles className="h-5 w-5 shrink-0" aria-hidden="true" />
                                <span>Asistente</span>
                            </Link>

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

                            <a
                                href={whatsAppUrl}
                                target="_blank"
                                rel="noopener noreferrer"
                                onClick={close}
                                className={cn(rowClass, "ph-no-capture")}
                            >
                                <MessageCircle className="h-5 w-5 shrink-0" aria-hidden="true" />
                                <span>WhatsApp</span>
                            </a>

                            <Link href="/aviso-legal" onClick={close} className={rowClass}>
                                <Scale className="h-5 w-5 shrink-0" aria-hidden="true" />
                                <span>Información legal</span>
                            </Link>
                        </div>

                        <div role="group" aria-label="Sesión" className={separatedGroupClass}>
                            <GroupHeading>Sesión</GroupHeading>
                            <button
                                type="button"
                                className={cn(rowClass, "text-red-600 hover:bg-red-50")}
                                onClick={() => {
                                    close();
                                    logout();
                                }}
                            >
                                <LogOut className="h-5 w-5 shrink-0" aria-hidden="true" />
                                <span>Cerrar sesión</span>
                            </button>
                        </div>
                    </div>
                </SheetContent>
            </Sheet>
            <ScopeSelectionDialog open={isScopeDialogOpen} onOpenChange={setIsScopeDialogOpen} />
        </>
    );
}
