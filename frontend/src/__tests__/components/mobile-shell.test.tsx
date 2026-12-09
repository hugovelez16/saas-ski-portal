import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import AppLayout from '@/app/(app)/layout';
import { useAuth } from '@/context/AuthContext';
import { useModules } from '@/hooks/useModules';
import { useQuery, UseQueryResult } from '@tanstack/react-query';
import { useMobileLayout } from '@/hooks/use-mobile-layout';

// Issue #301: shell movil (barra inferior y cabecera compacta) frente al shell de escritorio.

vi.mock('next/navigation', () => ({
    usePathname: vi.fn(() => '/dashboard'),
    useRouter: vi.fn(() => ({ push: vi.fn(), replace: vi.fn() })),
    useSearchParams: vi.fn(() => ({ get: vi.fn(() => null) })),
}));

vi.mock('@/context/AuthContext', () => ({
    useAuth: vi.fn(),
}));

vi.mock('@/hooks/useModules', () => ({
    useModules: vi.fn(),
}));

vi.mock('@/hooks/use-mobile-layout', () => ({
    useMobileLayout: vi.fn(),
}));

vi.mock('@/hooks/use-permissions', () => ({
    usePermissions: vi.fn(() => ({ canCreateWorkLog: true })),
}));

vi.mock('@tanstack/react-query', () => ({
    useQuery: vi.fn(),
}));

vi.mock('@/components/auth/scope-selection-dialog', () => ({
    ScopeSelectionDialog: () => <div data-testid="scope-dialog" />,
}));

vi.mock('@/components/support/support-report-context', () => ({
    useSupportReport: () => ({ openSupportReport: vi.fn() }),
}));

vi.mock('@/components/ui/sidebar', () => ({
    SidebarProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
    Sidebar: () => <aside data-testid="sidebar" />,
}));

vi.mock('@/components/help/help-button', () => ({
    HelpButton: () => null,
}));

vi.mock('@/components/push/push-preferences', () => ({
    PushInvitation: () => null,
}));

vi.mock('@/components/view-as-banner', () => ({
    ViewAsBanner: () => null,
}));

vi.mock('@/components/app-version', () => ({
    AppVersion: () => null,
}));

describe('Shell movil', () => {
    beforeEach(() => {
        vi.clearAllMocks();

        vi.mocked(useQuery).mockReturnValue({
            data: [{ id: 'c1', name: 'Escuela' }],
            isLoading: false,
        } as unknown as UseQueryResult<unknown, unknown>);

        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: false,
            hasModule: () => false,
        } as unknown as ReturnType<typeof useModules>);

        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'u1',
                email: 'trabajador@example.test',
                role: 'user',
                firstName: 'Ana',
                isPlatformAdmin: false,
                activeRole: 'worker',
                activeCompanyId: 'c1',
            },
            loading: false,
            logout: vi.fn(),
            stopImpersonation: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);
    });

    it('en modo movil muestra la barra inferior y la cabecera, sin Sidebar', () => {
        vi.mocked(useMobileLayout).mockReturnValue(true);

        render(
            <AppLayout>
                <div>Contenido</div>
            </AppLayout>
        );

        expect(document.querySelector('nav[aria-label="Navegación principal"]')).toBeInTheDocument();
        expect(screen.queryByTestId('sidebar')).not.toBeInTheDocument();
        expect(screen.getByRole('heading', { level: 1, name: 'Inicio' })).toBeInTheDocument();
        expect(screen.getByLabelText('Perfil')).toBeInTheDocument();
        expect(screen.getByText('Contenido')).toBeInTheDocument();
    });

    it('la cabecera movil usa bg-slate-900 y texto slate-50, sin indigo', () => {
        // Issue #317, identidad visual: cabecera en slate-900 con texto claro
        vi.mocked(useMobileLayout).mockReturnValue(true);

        render(
            <AppLayout>
                <div>Contenido</div>
            </AppLayout>
        );

        const header = document.querySelector('header');
        expect(header).not.toBeNull();
        expect(header).toHaveClass('bg-slate-900', 'text-slate-50');
        expect(header!.className).not.toContain('indigo');
    });

    it('el avatar de la cabecera tiene fondo bg-slate-700 y texto text-slate-50', () => {
        // Issue #317, identidad visual: avatar con contraste sobre la cabecera slate-900
        vi.mocked(useMobileLayout).mockReturnValue(true);

        render(
            <AppLayout>
                <div>Contenido</div>
            </AppLayout>
        );

        const avatar = screen.getByLabelText('Perfil');
        expect(avatar).toHaveClass('bg-slate-700', 'text-slate-50');
        expect(avatar.className).not.toContain('indigo');
    });

    it('en modo no movil muestra el Sidebar y no la barra inferior', () => {
        vi.mocked(useMobileLayout).mockReturnValue(false);

        render(
            <AppLayout>
                <div>Contenido</div>
            </AppLayout>
        );

        expect(screen.getByTestId('sidebar')).toBeInTheDocument();
        expect(document.querySelector('nav[aria-label="Navegación principal"]')).not.toBeInTheDocument();
    });

    it('la hoja Más muestra Cerrar sesión tras pulsar Más', () => {
        vi.mocked(useMobileLayout).mockReturnValue(true);

        render(
            <AppLayout>
                <div>Contenido</div>
            </AppLayout>
        );

        expect(screen.queryByText('Cerrar sesión')).not.toBeInTheDocument();
        fireEvent.click(screen.getByRole('button', { name: 'Más' }));
        expect(screen.getByText('Cerrar sesión')).toBeInTheDocument();
    });
});
