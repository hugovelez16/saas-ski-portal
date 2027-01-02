import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import AppLayout from '@/app/(app)/layout';
import { setMobileCreateDate } from '@/lib/mobile-create-date';

// Spec #822, seccion 5 (layout): titulo "Calendario" en /calendar-beta en el shell movil
// y fecha publicada por el calendario beta pasada como initialDate al dialogo del "+".

const mocks = vi.hoisted(() => ({
    pathname: '/calendar-beta',
    title: null as string | null,
    createProps: null as any,
}));

vi.mock('next/navigation', () => ({
    usePathname: () => mocks.pathname,
    useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
    useSearchParams: () => new URLSearchParams(),
}));

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({
        user: {
            id: 'u-1',
            email: 'worker@example.com',
            role: 'user',
            isPlatformAdmin: false,
            activeRole: 'worker',
            activeCompanyId: 'c-1',
        },
        loading: false,
        logout: vi.fn(),
        checkAuth: vi.fn(),
    }),
}));

vi.mock('@/hooks/use-mobile-layout', () => ({ useMobileLayout: () => true }));

vi.mock('@/hooks/useModules', () => ({
    useModules: () => ({ modules: [], isLoading: false, hasModule: () => true }),
}));

vi.mock('@/lib/api/companies', () => ({
    getMyCompanies: vi.fn(async () => [{ id: 'c-1', name: 'Escuela Norte' }]),
}));

vi.mock('@/components/mobile/mobile-header', () => ({
    MobileHeader: ({ title }: { title: string }) => {
        mocks.title = title;
        return <header data-testid="mobile-header">{title}</header>;
    },
}));

vi.mock('@/components/mobile/bottom-nav', () => ({
    BottomNav: ({ onCreate }: { onCreate?: () => void }) => (
        <button type="button" onClick={onCreate}>Añadir registro</button>
    ),
}));

vi.mock('@/components/mobile/mobile-create-work-log-dialog', () => ({
    MobileCreateWorkLogDialog: (props: any) => {
        mocks.createProps = props;
        return null;
    },
}));

vi.mock('@/components/mobile/more-sheet', () => ({ MoreSheet: () => null }));
vi.mock('@/components/mobile/back-button', () => ({ BackButton: () => null }));
vi.mock('@/components/push/push-preferences', () => ({ PushInvitation: () => null }));
vi.mock('@/components/push/sw-register', () => ({ SwRegister: () => null }));
vi.mock('@/components/unsaved-changes-guard', () => ({ UnsavedChangesGuard: () => null }));
vi.mock('@/components/view-as-banner', () => ({ ViewAsBanner: () => null }));
vi.mock('@/components/offline-banner', () => ({ OfflineBanner: () => null }));
vi.mock('@/components/help/help-button', () => ({ HelpButton: () => null }));
vi.mock('@/components/help/tutorial', () => ({
    TutorialProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));
vi.mock('@/components/app-splash', () => ({ AppSplash: () => null }));

const renderLayout = () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={client}>
            <AppLayout>
                <div>contenido</div>
            </AppLayout>
        </QueryClientProvider>,
    );
};

beforeEach(() => {
    mocks.pathname = '/calendar-beta';
    mocks.title = null;
    mocks.createProps = null;
    setMobileCreateDate(null);
});

afterEach(() => {
    setMobileCreateDate(null);
});

describe('AppLayout con /calendar-beta en movil', () => {
    // Spec #822, seccion 5: mobileTitle es "Calendario" para /calendar-beta.
    it('el titulo de la barra movil es "Calendario"', async () => {
        renderLayout();

        expect(await screen.findByTestId('mobile-header')).toHaveTextContent('Calendario');
        expect(mocks.title).toBe('Calendario');
    });

    // Spec #822, seccion 5: el "+" pasa la fecha publicada por el calendario como initialDate.
    it('el + pasa la fecha publicada por el calendario beta como initialDate', async () => {
        setMobileCreateDate(new Date(2027, 0, 15, 12));
        renderLayout();
        await screen.findByTestId('mobile-header');

        fireEvent.click(screen.getByRole('button', { name: 'Añadir registro' }));

        expect(mocks.createProps.open).toBe(true);
        expect(mocks.createProps.initialDate.getDate()).toBe(15);
    });

    it('el + sin fecha publicada pasa initialDate nulo', async () => {
        renderLayout();
        await screen.findByTestId('mobile-header');

        fireEvent.click(screen.getByRole('button', { name: 'Añadir registro' }));

        expect(mocks.createProps.initialDate ?? null).toBeNull();
    });
});
