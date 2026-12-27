"use client";

import { useEffect } from 'react';
import { usePathname } from 'next/navigation';
import { MoreHorizontal, Plus, type LucideIcon } from 'lucide-react';
import { TransitionLink } from '@/components/transition-link';
import { usePermissions } from '@/hooks/use-permissions';
import { useVisualViewport } from '@/hooks/use-visual-viewport';
import { registerTabOrder } from '@/lib/nav-direction';
import { cn } from '@/lib/utils';

// Issue #301: barra de navegacion inferior del shell movil.
export interface BottomNavItem {
    href: string;
    label: string;
    icon: LucideIcon;
}

interface BottomNavProps {
    items: BottomNavItem[];
    onCreate?: () => void;
    onOpenMore: () => void;
    moreActive?: boolean;
}

const isActivePath = (pathname: string, href: string) =>
    pathname === href || pathname.startsWith(href + '/');

const tabClass = (active: boolean) =>
    [
        'tap-feedback flex min-h-16 flex-1 flex-col items-center justify-center gap-0.5 rounded-md text-xs landscape:min-h-12 landscape:flex-row landscape:gap-2 active:bg-slate-200',
        active ? 'bg-slate-100 text-slate-900' : 'text-slate-500',
    ].join(' ');

export function BottomNav({ items, onCreate, onOpenMore, moreActive = false }: BottomNavProps) {
    const pathname = usePathname();
    const { canCreateWorkLog, hasActiveWorkLogTypes } = usePermissions();
    const { keyboardOpen } = useVisualViewport();
    const showCreate = Boolean(onCreate) && canCreateWorkLog && hasActiveWorkLogTypes;

    // Issue #645: el orden de las pestañas decide la direccion de las transiciones entre ellas.
    useEffect(() => {
        registerTabOrder(items.map((item) => item.href));
    }, [items]);

    const renderItem = (item: BottomNavItem) => {
        const active = isActivePath(pathname, item.href);
        const Icon = item.icon;
        return (
            <TransitionLink
                key={item.href}
                href={item.href}
                aria-current={active ? 'page' : undefined}
                className={tabClass(active)}
            >
                <Icon className="h-6 w-6" aria-hidden="true" />
                <span className="text-xs">{item.label}</span>
            </TransitionLink>
        );
    };

    return (
        <nav
            aria-label="Navegación principal"
            aria-hidden={keyboardOpen || undefined}
            data-keyboard-open={keyboardOpen ? 'true' : undefined}
            data-tutorial="bottom-nav"
            className={cn(
                'fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] landscape:pl-[env(safe-area-inset-left)] landscape:pr-[env(safe-area-inset-right)]',
                keyboardOpen && 'pointer-events-none hidden',
            )}
        >
            <div className="flex items-end justify-around px-1 landscape:items-center">
                {items.slice(0, 2).map(renderItem)}

                {showCreate && (
                    <div className="flex flex-1 justify-center">
                        <button
                            type="button"
                            onClick={onCreate}
                            aria-label="Añadir registro"
                            className="tap-feedback -mt-4 flex h-14 w-14 items-center justify-center rounded-full bg-slate-900 text-slate-50 shadow-md landscape:mt-0 landscape:h-11 landscape:w-11 active:bg-slate-700"
                        >
                            <Plus className="h-6 w-6" aria-hidden="true" />
                        </button>
                    </div>
                )}

                {items.slice(2).map(renderItem)}

                <button
                    type="button"
                    aria-label="Más"
                    data-tutorial="more"
                    onClick={onOpenMore}
                    className={tabClass(moreActive)}
                >
                    <MoreHorizontal className="h-6 w-6" aria-hidden="true" />
                    <span className="text-xs">Más</span>
                </button>
            </div>
        </nav>
    );
}
