"use client";

import { useSyncExternalStore } from "react";
import Link from "next/link";
import { GraduationCap, Ghost, LifeBuoy, LogOut, Smartphone, Sparkles, User, type LucideIcon } from "lucide-react";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { markOverlayNavigation } from "@/hooks/use-close-on-back";
import { useAuth } from "@/context/AuthContext";
import { useNovedades } from "@/context/NovedadesContext";
import { NovedadesPunto } from "@/components/novedades-punto";
import { AppVersion, VERSION_LABEL } from "@/components/app-version";
import { useSupportReport } from "@/components/support/support-report-context";
import { useTutorial } from "@/components/help/tutorial";
import { INSTALL_IPHONE_STEP_ID, resolveIphoneInstallVariant, type IphoneInstallVariant } from "@/lib/help";
import { detectPushEnvironment } from "@/lib/push-platform";
import { cn } from "@/lib/utils";

// Issue #301: hoja "Más" del shell movil con las entradas que no caben en la barra.
// Issue #327: las entradas se agrupan en Secciones, Cuenta, Ayuda y novedades y Sesión.
// Issue #557: sin titulos de grupo y sin las filas Cambiar contexto, Asistente, WhatsApp e Informacion
// legal (viven en el perfil y en la ayuda de la cabecera, #559) para que la hoja quepa sin scroll.
// Issue #614: fila Novedades en el grupo Ayuda y novedades, con el punto de novedades sin ver.
// Issue #625: la fila que lanza el tutorial se llama Tutorial.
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

const subscribeNoop = () => () => {};
const getServerInstallVariant = (): IphoneInstallVariant | null => null;
const getClientInstallVariant = (): IphoneInstallVariant | null =>
    resolveIphoneInstallVariant(detectPushEnvironment());

export function MoreSheet({ open, onOpenChange, items }: MoreSheetProps) {
    const { user, logout, stopImpersonation } = useAuth();
    const { openSupportReport } = useSupportReport();
    const { abrirNovedades, hayNovedadesNuevas } = useNovedades();
    const { start, startAtStep } = useTutorial();
    const installVariant = useSyncExternalStore(
        subscribeNoop,
        getClientInstallVariant,
        getServerInstallVariant,
    );
    const showInstallButton = installVariant !== null;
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
                            <Link href="/profile" onClick={close} className={rowClass}>
                                <User className="h-5 w-5 shrink-0" aria-hidden="true" />
                                <span>Perfil</span>
                            </Link>

                            {user?.isImpersonated && (
                                <button
                                    type="button"
                                    className={cn(rowClass, "bg-amber-50 text-amber-700 hover:bg-amber-100")}
                                    onClick={() => {
                                        markOverlayNavigation();
                                        close();
                                        stopImpersonation();
                                    }}
                                >
                                    <Ghost className="h-5 w-5 shrink-0" aria-hidden="true" />
                                    <span>Finalizar simulación</span>
                                </button>
                            )}
                        </div>

                        <div role="group" aria-label="Ayuda y novedades" className={separatedGroupClass}>
                            <button
                                type="button"
                                className={rowClass}
                                onClick={() => {
                                    close();
                                    // Tras cerrar la hoja, Radix devuelve el foco al disparador; el tutorial se abre despues.
                                    setTimeout(start, 0);
                                }}
                            >
                                <GraduationCap className="h-5 w-5 shrink-0" aria-hidden="true" />
                                <span>Tutorial</span>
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

                            <button
                                type="button"
                                className={rowClass}
                                onClick={() => {
                                    close();
                                    // Tras cerrar la hoja, Radix devuelve el foco al disparador; las novedades se abren despues.
                                    setTimeout(abrirNovedades, 0);
                                }}
                                aria-label={`Novedades, versión ${VERSION_LABEL}${hayNovedadesNuevas ? ", hay novedades nuevas" : ""}`}
                            >
                                <Sparkles className="h-5 w-5 shrink-0" aria-hidden="true" />
                                <span>Novedades</span>
                                <AppVersion className="ml-auto" />
                                <NovedadesPunto />
                            </button>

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
                        </div>

                        <div role="group" aria-label="Sesión" className={separatedGroupClass}>
                            <button
                                type="button"
                                className={cn(rowClass, "text-red-600 hover:bg-red-50")}
                                onClick={() => {
                                    markOverlayNavigation();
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
        </>
    );
}
