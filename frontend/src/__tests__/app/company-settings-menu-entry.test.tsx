import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import AppLayout from '@/app/(app)/layout';
import { useAuth } from '@/context/AuthContext';
import { useModules } from '@/hooks/useModules';
import { useMobileLayout } from '@/hooks/use-mobile-layout';
import { useQuery, UseQueryResult } from '@tanstack/react-query';

// Issue #492: entrada "Ajustes" del menu del manager (enlace a /manager/settings).
// Solo la ve el manager activo o un platform admin en contexto manager.
// En el shell movil la entrada aparece en la hoja "Mas".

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
    usePermissions: vi.fn(() => ({ canCreateWorkLog: true, hasActiveWorkLogTypes: true })),
}));

vi.mock('@tanstack/react-query', () => ({
    useQuery: vi.fn(),
    useQueryClient: vi.fn(() => ({ invalidateQueries: vi.fn() })),
}));

vi.mock('@/components/auth/scope-selection-dialog', () => ({
    ScopeSelectionDialog: () => <div data-testid="scope-dialog" />,
}));

vi.mock('@/components/ui/button', () => ({
    Button: ({ children, ...props }: React.ComponentPropsWithoutRef<'button'>) => <button {...props}>{children}</button>,
}));

vi.mock('@/components/work-log/user-dialog', () => ({
    UserCreateWorkLogDialog: () => null,
}));

vi.mock('@/components/work-log/manager-add-log-dialog', () => ({
    ManagerAddWorkLogDialog: () => null,
}));

vi.mock('@/components/support/support-report-context', () => ({
    useSupportReport: () => ({ openSupportReport: vi.fn() }),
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
    VERSION_LABEL: 'v1.5.0',
}));

vi.mock('framer-motion', () => ({
    motion: {
        span: ({ children, ...props }: React.ComponentPropsWithoutRef<'span'>) => <span {...props}>{children}</span>,
        div: ({ children, ...props }: React.ComponentPropsWithoutRef<'div'>) => <div {...props}>{children}</div>,
        aside: ({ children, ...props }: React.ComponentPropsWithoutRef<'aside'>) => <aside {...props}>{children}</aside>,
    },
    AnimatePresence: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

const EMPRESA_ID = 'empresa-1';
const ETIQUETA = 'Ajustes';
const HREF = '/manager/settings';

function usuario(activeRole: 'manager' | 'worker' | undefined, isPlatformAdmin = false) {
    return {
        id: 'usuario-1',
        email: 'usuario@example.test',
        role: isPlatformAdmin ? 'admin' : 'user',
        isPlatformAdmin,
        activeRole,
        activeCompanyId: EMPRESA_ID,
    };
}

function configurar(user: ReturnType<typeof usuario>) {
    vi.mocked(useAuth).mockReturnValue({
        user,
        loading: false,
        logout: vi.fn(),
    } as unknown as ReturnType<typeof useAuth>);

    vi.mocked(useModules).mockReturnValue({
        modules: [],
        isLoading: false,
        hasModule: () => false,
    } as unknown as ReturnType<typeof useModules>);

    vi.mocked(useQuery).mockReturnValue({
        data: [{ id: EMPRESA_ID, name: 'Empresa de prueba', role: 'manager' }],
        isLoading: false,
    } as unknown as UseQueryResult<unknown, unknown>);
}

function renderLayout() {
    return render(
        <AppLayout>
            <div>Contenido</div>
        </AppLayout>,
    );
}

describe('Menu del manager: entrada de ajustes de empresa', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        vi.mocked(useMobileLayout).mockReturnValue(false);
    });

    // Issue #492: el manager ve "Ajustes" en el menu lateral, enlazado a /manager/settings
    it('muestra la entrada "Ajustes" al manager, enlazada a /manager/settings', () => {
        configurar(usuario('manager'));

        renderLayout();

        const enlace = screen.getByText(ETIQUETA).closest('a');
        expect(enlace).toHaveAttribute('href', HREF);
    });

    // Issue #492: un platform admin en contexto manager tambien ve la entrada
    it('muestra la entrada "Ajustes" al platform admin con activeRole manager', () => {
        configurar(usuario('manager', true));

        renderLayout();

        expect(screen.getByText(ETIQUETA)).toBeInTheDocument();
    });

    // Issue #492: un worker no ve la entrada de ajustes de empresa
    it('no muestra la entrada "Ajustes" a un worker', () => {
        configurar(usuario('worker'));

        renderLayout();

        expect(screen.queryByText(ETIQUETA)).not.toBeInTheDocument();
    });

    // Issue #492: sin activeRole el platform admin esta en Administracion Plataforma, sin entrada de empresa
    it('no muestra la entrada "Ajustes" al platform admin sin activeRole', () => {
        configurar(usuario(undefined, true));

        renderLayout();

        expect(screen.queryByText(ETIQUETA)).not.toBeInTheDocument();
    });

    // Issue #492: platform admin en contexto worker no ve la entrada de ajustes de manager
    it('no muestra la entrada "Ajustes" al platform admin con activeRole worker', () => {
        configurar(usuario('worker', true));

        renderLayout();

        expect(screen.queryByText(ETIQUETA)).not.toBeInTheDocument();
    });

    // Issue #492: en el shell movil la entrada aparece en la hoja "Mas" del manager
    it('en modo movil muestra "Ajustes" al manager dentro de la hoja Mas', () => {
        vi.mocked(useMobileLayout).mockReturnValue(true);
        configurar(usuario('manager'));

        renderLayout();

        fireEvent.click(screen.getByRole('button', { name: 'Más' }));

        const enlace = screen.getByText(ETIQUETA).closest('a');
        expect(enlace).toHaveAttribute('href', HREF);
    });

    // Issue #492: en el shell movil un worker no ve "Ajustes" ni al abrir la hoja Mas
    it('en modo movil no muestra "Ajustes" a un worker aunque abra la hoja Mas', () => {
        vi.mocked(useMobileLayout).mockReturnValue(true);
        configurar(usuario('worker'));

        renderLayout();

        fireEvent.click(screen.getByRole('button', { name: 'Más' }));

        expect(screen.queryByText(ETIQUETA)).not.toBeInTheDocument();
    });
});
