"use client";

import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getMyCompanies } from "@/lib/api/companies";
import { CompanyResponse, MyCompany } from "@/lib/types";
import { useAuth } from "@/context/AuthContext";
import { LayoutDashboard, FileText, Calendar, Users, Building2, Banknote, CalendarDays, Package, ScrollText, BarChart3, Bell, LifeBuoy, LucideIcon, Settings, Euro } from "lucide-react";
import { Sidebar, SidebarProvider } from "@/components/ui/sidebar";
import { Button } from "@/components/ui/button";
import { Suspense } from "react";
import { useModules } from "@/hooks/useModules";
import { PushInvitation } from "@/components/push/push-preferences";
import { SwRegister } from "@/components/push/sw-register";
import { UnsavedChangesGuard } from "@/components/unsaved-changes-guard";
import { ViewAsBanner } from "@/components/view-as-banner";
import { OfflineBanner } from "@/components/offline-banner";
import { HelpButton } from "@/components/help/help-button";
import { TutorialProvider } from "@/components/help/tutorial";
import { BottomNav, type BottomNavItem } from "@/components/mobile/bottom-nav";
import { MobileCreateWorkLogDialog } from "@/components/mobile/mobile-create-work-log-dialog";
import { MobileHeader } from "@/components/mobile/mobile-header";
import { BackButton } from "@/components/mobile/back-button";
import { MoreSheet } from "@/components/mobile/more-sheet";
import { useMobileLayout } from "@/hooks/use-mobile-layout";
// Issue #645: restauracion de scroll del contenedor movil.
import { useScrollRestoration } from "@/hooks/use-scroll-restoration";
import { scrollFocusedFieldIntoView, useVisualViewport } from "@/hooks/use-visual-viewport";
import { cn } from "@/lib/utils";
import { CONTACT_EMAIL } from "@/lib/config";
import { SUSPENDED_COMPANY_MESSAGE } from "@/lib/api";
import { getMobileCreateDate } from "@/lib/mobile-create-date";
import { AppSplash } from "@/components/app-splash";
import { isPasswordChangePending } from "@/lib/password-change-pending";

interface SidebarNavItem {
    href: string;
    label: string;
    icon: LucideIcon;
}

const MODULE_SIDEBAR_REGISTRY: Record<string, {
    href: string;
    label: string;
    icon: LucideIcon;
    allowedRoles: ("manager" | "worker")[];
}> = {
    "worker_daily_report": {
        href: "/daily-report",
        label: "Parte Diario",
        icon: FileText,
        allowedRoles: ["worker"],
    },
    "reports": {
        href: "/manager/reports",
        label: "Informes",
        icon: FileText,
        allowedRoles: ["manager"],
    },
    "push_notifications": {
        href: "/manager/notifications",
        label: "Avisos al equipo",
        icon: Bell,
        allowedRoles: ["manager"],
    }
};

/**
 * Issue #649: bloquea el scroll del documento mientras el shell movil esta montado,
 * restaurando los valores previos al desmontar.
 */
function LockDocumentScroll(): null {
    useEffect(() => {
        const html = document.documentElement;
        const body = document.body;
        const prev = {
            htmlOverflow: html.style.overflow,
            htmlOverscroll: html.style.overscrollBehavior,
            bodyOverflow: body.style.overflow,
            bodyOverscroll: body.style.overscrollBehavior,
        };
        html.style.overflow = "hidden";
        html.style.overscrollBehavior = "none";
        body.style.overflow = "hidden";
        body.style.overscrollBehavior = "none";
        return () => {
            html.style.overflow = prev.htmlOverflow;
            html.style.overscrollBehavior = prev.htmlOverscroll;
            body.style.overflow = prev.bodyOverflow;
            body.style.overscrollBehavior = prev.bodyOverscroll;
        };
    }, []);
    return null;
}

function AppLayoutContent({ children }: { children: React.ReactNode }) {
    const { user, loading, logout } = useAuth();
    const router = useRouter();
    const pathname = usePathname();
    const isMobileLayout = useMobileLayout();
    const [moreOpen, setMoreOpen] = useState(false);
    const [createWorkLogOpen, setCreateWorkLogOpen] = useState(false);
    // Issue #822: fecha publicada por la pantalla al pulsar el "+".
    const [createWorkLogDate, setCreateWorkLogDate] = useState<Date | null>(null);
    const { height: viewportHeight, offsetTop, keyboardOpen } = useVisualViewport();
    const mobileMainRef = useRef<HTMLElement | null>(null);
    const wasKeyboardOpenRef = useRef(false);
    const isHelpPage = pathname === "/help" || pathname.startsWith("/help/");

    useEffect(() => {
        const wasOpen = wasKeyboardOpenRef.current;
        wasKeyboardOpenRef.current = keyboardOpen;
        if (!isMobileLayout || typeof window.scrollTo !== "function") return;
        // Issue #649: offsetTop del hook es 0 con teclado cerrado; se lee tambien el valor bruto.
        const rawOffsetTop = window.visualViewport?.offsetTop ?? 0;
        if ((keyboardOpen || wasOpen) && (offsetTop > 0 || rawOffsetTop > 0 || window.scrollY > 0)) {
            window.scrollTo(0, 0);
        }
    }, [isMobileLayout, keyboardOpen, offsetTop]);

    useEffect(() => {
        if (isMobileLayout && !isHelpPage && keyboardOpen) {
            scrollFocusedFieldIntoView(mobileMainRef.current);
        }
    }, [isMobileLayout, isHelpPage, keyboardOpen, viewportHeight]);

    const handleMobileFocusCapture = useCallback((event: React.FocusEvent<HTMLElement>) => {
        if (isHelpPage) return;
        scrollFocusedFieldIntoView(mobileMainRef.current, event.target);
    }, [isHelpPage]);

    // Issue #645: restaura el scroll del <main> movil al volver atras (se llama antes de cualquier return condicional).
    useScrollRestoration(mobileMainRef, pathname);

    const adminNavItems = [
        { href: "/admin/companies", label: "Gestión de Empresas", icon: Building2 },
        { href: "/admin/daily-reports", label: "Parte Diario", icon: FileText },
        { href: "/admin/users", label: "Usuarios", icon: Users },
        { href: "/admin/modules", label: "Módulos", icon: Package },
        { href: "/admin/audit-logs", label: "Auditoría", icon: ScrollText },
        { href: "/admin/support-reports", label: "Reportes de soporte", icon: LifeBuoy },
        { href: "/admin/notifications", label: "Notificaciones", icon: Bell },
        { href: "/admin/usage-report", label: "Informe de uso", icon: BarChart3 },
    ];

    const workerNavItems = [
        { href: "/dashboard", label: "Inicio", icon: LayoutDashboard },
        { href: "/list", label: "Turnos", icon: FileText },
        { href: "/calendar", label: "Calendario", icon: Calendar },
    ];

    // Issue #493: tarifas y tipos de turno del usuario, fuera de /profile.
    const myRatesNavItem: SidebarNavItem = { href: "/my-rates", label: "Mis tarifas", icon: Euro };

    // Issue #496: informe propio, gratis y sin depender de modulos.
    const myReportsNavItem: SidebarNavItem = { href: "/reports", label: "Informes Personales", icon: FileText };

    // (commonNavItems removed as we move Informes to specific sections)

    // Company Selection Guard (Legacy removed as we now use context switching)

    // Fetch My Companies (Used for both Manager and Worker special access)
    const { data: myCompanies = [], isLoading: loadingCompanies } = useQuery<MyCompany[]>({
        queryFn: getMyCompanies,
        queryKey: ['myCompanies'],
        enabled: !!user && !isPasswordChangePending(user)
    });

    // ... (managedCompanies removed as legacy switcher is gone)

    // Empresa activa: sale del token (user.activeCompanyId); sin ella, la primera del usuario
    const targetCompanyId = user?.activeCompanyId || (myCompanies.length > 0 ? myCompanies[0].id : null);
    const { modules = [], isLoading: loadingModules } = useModules(targetCompanyId || undefined);

    // Build Nav Groups
    const navGroups: { label?: string; sensitiveLabel?: boolean; items: SidebarNavItem[] }[] = [];

    const isPlatformAdmin = user?.role === 'admin' || user?.isPlatformAdmin;
    const activeRole = user?.activeRole;

    // Helper to get active modules for the current role
    const getActiveModuleItems = (role: "manager" | "worker"): (SidebarNavItem & { codeName: string })[] => {
        return modules
            .map(mod => {
                const config = MODULE_SIDEBAR_REGISTRY[mod.codeName];
                if (!config || !config.allowedRoles.includes(role)) return null;

                return {
                    href: config.href,
                    label: config.label,
                    icon: config.icon,
                    codeName: mod.codeName
                };
            })
            .filter((item): item is (SidebarNavItem & { codeName: string }) => item !== null);
    };

    // Platform Admin Logic: Exclusive visibility
    if (isPlatformAdmin) {
        // Platform Admin Group - Show only if we have not switched to manager or worker context
        if (!activeRole) {
            navGroups.push({
                label: "Administración Plataforma",
                items: adminNavItems
            });
        }

        // Show Manager/Worker groups ONLY if they have explicitly switched context to one
        if (activeRole === 'manager') {
            const activeCompany = myCompanies.find(c => c.id === targetCompanyId);
            const activeModuleItems = getActiveModuleItems("manager");

            const managerItems = [
                { href: "/manager/dashboard", label: "Dashboard", icon: LayoutDashboard },
                { href: "/manager/calendar", label: "Calendario", icon: Calendar },
            ];

            const dailyReportItem = activeModuleItems.find(item => item.codeName === "worker_daily_report");
            if (dailyReportItem) {
                managerItems.push(dailyReportItem);
            }

            managerItems.push(
                { href: "/manager/users", label: "Usuarios", icon: Users },
                { href: "/manager/shifts", label: "Turnos", icon: CalendarDays },
                { href: "/manager/billing", label: "Facturación", icon: Banknote }
            );

            const pushItem = activeModuleItems.find(item => item.codeName === "push_notifications");
            if (pushItem) {
                managerItems.push(pushItem);
            }

            const reportsItem = activeModuleItems.find(item => item.codeName === "reports");
            if (reportsItem) {
                managerItems.push(reportsItem);
            }

            managerItems.push(myRatesNavItem);
            managerItems.push({ href: "/manager/settings", label: "Ajustes", icon: Settings });

            navGroups.push({
                label: activeCompany?.name || "Mi escuela",
                sensitiveLabel: Boolean(activeCompany?.name),
                items: managerItems
            });
        } else if (activeRole === 'worker') {
            const items = [...workerNavItems, myRatesNavItem, myReportsNavItem];

            navGroups.push({
                label: "Mi trabajo",
                items: items
            });
        }
    } else {
        // Regular User Logic (Current behavior)
        if (activeRole === 'worker') {
            const activeModuleItems = getActiveModuleItems("worker");
            const items = [...workerNavItems, myRatesNavItem];

            const dailyReportItem = activeModuleItems.find(item => item.codeName === "worker_daily_report");
            if (dailyReportItem) {
                items.push(dailyReportItem);
            }

            items.push(myReportsNavItem);

            navGroups.push({
                label: "Perfil de Trabajador",
                items: items
            });
        }

        if (activeRole === 'manager') {
            const activeCompany = myCompanies.find(c => c.id === targetCompanyId);
            const activeModuleItems = getActiveModuleItems("manager");

            const managerItems = [
                { href: "/manager/dashboard", label: "Dashboard", icon: LayoutDashboard },
                { href: "/manager/calendar", label: "Calendario", icon: Calendar },
            ];

            const dailyReportItem = activeModuleItems.find(item => item.codeName === "worker_daily_report");
            if (dailyReportItem) {
                managerItems.push(dailyReportItem);
            }

            managerItems.push(
                { href: "/manager/users", label: "Usuarios", icon: Users },
                { href: "/manager/shifts", label: "Turnos", icon: CalendarDays },
                { href: "/manager/billing", label: "Facturación", icon: Banknote }
            );

            const pushItem = activeModuleItems.find(item => item.codeName === "push_notifications");
            if (pushItem) {
                managerItems.push(pushItem);
            }

            const reportsItem = activeModuleItems.find(item => item.codeName === "reports");
            if (reportsItem) {
                managerItems.push(reportsItem);
            }

            managerItems.push(myRatesNavItem);
            managerItems.push({ href: "/manager/settings", label: "Ajustes", icon: Settings });

            navGroups.push({
                label: activeCompany?.name || "Gestión",
                sensitiveLabel: Boolean(activeCompany?.name),
                items: managerItems
            });
        }
    }

    // (Account Group removed: Informes moved to Manager/Worker sections)

    // Shell movil (issue #301): items de la barra inferior y de la hoja "Mas" segun rol.
    let mobileBarItems: BottomNavItem[] = [];
    let canShowMobileCreate = false;
    if (activeRole === 'worker') {
        mobileBarItems = [
            { href: "/dashboard", label: "Inicio", icon: LayoutDashboard },
            { href: "/calendar", label: "Calendario", icon: Calendar },
            { href: "/list", label: "Turnos", icon: CalendarDays },
        ];
        canShowMobileCreate = true;
    } else if (activeRole === 'manager') {
        mobileBarItems = [
            { href: "/manager/dashboard", label: "Inicio", icon: LayoutDashboard },
            { href: "/manager/calendar", label: "Calendario", icon: Calendar },
            { href: "/manager/shifts", label: "Turnos", icon: CalendarDays },
        ];
        canShowMobileCreate = true;
    } else if (isPlatformAdmin) {
        mobileBarItems = [
            { href: "/admin/companies", label: "Empresas", icon: Building2 },
            { href: "/admin/users", label: "Usuarios", icon: Users },
            { href: "/admin/modules", label: "Módulos", icon: Package },
        ];
    }
    const barHrefs = new Set(mobileBarItems.map((item) => item.href));
    const moreItems = navGroups
        .flatMap((group) => group.items)
        .filter((item) => !barHrefs.has(item.href));

    const allNavItems = navGroups.flatMap((group) => group.items);
    const matchedItem = allNavItems.find(
        (item) => pathname === item.href || pathname.startsWith(item.href + "/")
    );
    const mobileTitle = pathname === "/calendar-beta"
        ? "Calendario"
        : matchedItem
        ? matchedItem.label
        : pathname === "/profile" || pathname.startsWith("/profile/")
          ? "Perfil"
          : "Vesotel";

    // Issue #532 y #756: sin "Volver" en las raices de la barra; en el resto, reserva al padre mas cercano del menu. Lo usan el shell movil y el de escritorio.
    const backHref = barHrefs.has(pathname)
        ? undefined
        : [...allNavItems, ...mobileBarItems]
              .map((item) => item.href)
              .filter((href) => pathname.startsWith(href + "/"))
              .sort((a, b) => b.length - a.length)[0] ?? mobileBarItems[0]?.href ?? "/";

    useEffect(() => {
        if (!loading) {
            if (!user) {
                router.push('/login');
            } else if (isPasswordChangePending(user) && pathname !== '/force-change-password') {
                router.push('/force-change-password');
            }
        }
    }, [user, loading, router, pathname]);

    if (loading || loadingModules || loadingCompanies) {
        return <AppSplash />;
    }

    if (!user) return null;

    // Issue #535 (R-ACC-107): con el cambio pendiente la API responde 403 al resto de rutas; va antes del aviso "sin empresa".
    if (isPasswordChangePending(user)) {
        if (pathname !== '/force-change-password') return <AppSplash />;
        return (
            <div className="flex min-h-screen items-center justify-center bg-slate-50 p-4">
                <main className="w-full max-w-md">
                    {children}
                </main>
            </div>
        );
    }

    // "No Company" Warning Screen
    if (user.role !== 'admin' && myCompanies.length === 0 && !loading) {
        return (
            <div className="flex flex-col items-center justify-center min-h-screen bg-slate-50 p-6 text-center">
                <div className="max-w-md w-full bg-white p-8 rounded-xl shadow-lg border border-slate-200">
                    <div className="w-16 h-16 bg-amber-100 rounded-full flex items-center justify-center mx-auto mb-6">
                        <Building2 className="w-8 h-8 text-amber-600" />
                    </div>
                    <h1 className="text-2xl font-bold text-slate-900 mb-4">No estás vinculado a ninguna empresa</h1>
                    <p className="text-slate-600 mb-8">
                        Para poder acceder al sistema, tu usuario debe estar vinculado a al menos una empresa.
                        Por favor, ponte en contacto con el administrador para solicitar acceso.
                    </p>
                    <p className="text-sm text-slate-500 mb-8">{SUSPENDED_COMPANY_MESSAGE}</p>
                    {CONTACT_EMAIL && (
                        <div className="bg-slate-50 p-4 rounded-lg border border-slate-100 mb-8">
                            <p className="text-sm font-medium text-slate-500 uppercase tracking-wider mb-1">Contacto del administrador</p>
                            <a href={`mailto:${CONTACT_EMAIL}`} className="text-indigo-600 font-bold hover:underline" data-selectable>
                                {CONTACT_EMAIL}
                            </a>
                        </div>
                    )}
                    <Button 
                        variant="outline" 
                        onClick={() => {
                            logout();
                        }}
                        className="w-full"
                    >
                        Cerrar sesión
                    </Button>
                </div>
            </div>
        );
    }

    // ... (showCompanySwitcher removed)

    // ... (previous logic)

    if (isMobileLayout) {
        return (
            <TutorialProvider>
                <SidebarProvider>
                    <div
                        data-mobile-shell="true"
                        className={cn(
                            "fixed inset-0 flex h-dvh flex-col overflow-hidden bg-slate-50 landscape:pl-[env(safe-area-inset-left)] landscape:pr-[env(safe-area-inset-right)]",
                            isHelpPage && "overscroll-none",
                        )}
                        style={
                            keyboardOpen && viewportHeight !== null
                                ? { height: `${viewportHeight}px`, top: `${offsetTop}px` }
                                : undefined
                        }
                    >
                        {/* Issue #649: bloqueo del scroll del documento solo con el shell movil montado. */}
                        <LockDocumentScroll />
                        <MobileHeader title={mobileTitle} backHref={backHref} />
                        <OfflineBanner />
                        <main
                            ref={mobileMainRef}
                            onFocusCapture={handleMobileFocusCapture}
                            className={cn(
                                "flex min-h-0 flex-1 flex-col overflow-x-hidden overscroll-contain",
                                isHelpPage ? "overflow-hidden" : "overflow-y-auto",
                                keyboardOpen ? "pb-0" : "pb-[calc(5rem+env(safe-area-inset-bottom))] landscape:pb-[calc(3.5rem+env(safe-area-inset-bottom))]",
                            )}
                        >
                            <ViewAsBanner />
                            <div
                                data-tutorial="content"
                                data-mobile-content=""
                                className={cn(
                                    "flex-1 p-4 has-[[data-fill-viewport]]:flex has-[[data-fill-viewport]]:flex-col",
                                    isHelpPage && "flex min-h-0 flex-col",
                                    isHelpPage && keyboardOpen && "pb-2",
                                )}
                            >
                                {user.activeCompanyId && (
                                    <PushInvitation companyId={user.activeCompanyId} userId={user.id} />
                                )}
                                {children}
                            </div>
                        </main>
                        <BottomNav
                            items={mobileBarItems}
                            onCreate={canShowMobileCreate ? () => {
                                setCreateWorkLogDate(getMobileCreateDate());
                                setCreateWorkLogOpen(true);
                            } : undefined}
                            onOpenMore={() => setMoreOpen(true)}
                            moreActive={moreOpen}
                        />
                        <MoreSheet open={moreOpen} onOpenChange={setMoreOpen} items={moreItems} />
                        {canShowMobileCreate && (
                            <MobileCreateWorkLogDialog
                                open={createWorkLogOpen}
                                onOpenChange={setCreateWorkLogOpen}
                                activeRole={activeRole === 'manager' ? 'manager' : 'worker'}
                                user={user}
                                initialDate={createWorkLogDate}
                            />
                        )}
                    </div>
                </SidebarProvider>
            </TutorialProvider>
        );
    }

    return (
        <TutorialProvider>
            <SidebarProvider>
                <div
                    className={cn(
                        "flex flex-col md:flex-row bg-slate-50",
                        isHelpPage ? "h-dvh overflow-hidden" : "min-h-screen",
                    )}
                >
                    <Sidebar
                        navGroups={navGroups}
                    />
                    <main
                        className={cn(
                            "flex flex-1 flex-col overflow-x-hidden",
                            isHelpPage && "min-h-0 overflow-hidden",
                        )}
                    >
                        <OfflineBanner />
                        <ViewAsBanner />
                        {/* Issue #756: flecha de volver en escritorio, con el mismo destino que en movil. */}
                        {backHref && (
                            <header className="flex shrink-0 px-4 pt-2 md:px-8 md:pt-4 print:hidden">
                                <BackButton fallbackHref={backHref} className="-ml-3 text-slate-700 hover:bg-slate-200" />
                            </header>
                        )}
                        <div
                            data-tutorial="content"
                            className={cn(
                                "flex-1 p-4 md:p-8",
                                isHelpPage && "flex min-h-0 flex-col",
                            )}
                        >
                            {user.activeCompanyId && (
                                <PushInvitation companyId={user.activeCompanyId} userId={user.id} />
                            )}
                            {children}
                        </div>
                    </main>
                    <HelpButton />
                </div>
            </SidebarProvider>
        </TutorialProvider>
    );
}

export default function AppLayout({ children }: { children: React.ReactNode }) {
    return (
        <Suspense fallback={<AppSplash />}>
            <SwRegister />
            <UnsavedChangesGuard />
            <AppLayoutContent>{children}</AppLayoutContent>
        </Suspense>
    );
}
