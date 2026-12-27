import React from 'react';
import { render, screen, fireEvent, act, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { usePathname } from 'next/navigation';
import AppLayout from '@/app/(app)/layout';
import { useAuth } from '@/context/AuthContext';
import { useModules } from '@/hooks/useModules';
import { useQuery, UseQueryResult } from '@tanstack/react-query';
import { useMobileLayout } from '@/hooks/use-mobile-layout';

// Issue #301: shell movil (barra inferior y cabecera compacta) frente al shell de escritorio.

const navMocks = vi.hoisted(() => ({
    push: vi.fn(),
    replace: vi.fn(),
    invalidateQueries: vi.fn(),
}));

vi.mock('next/navigation', () => ({
    usePathname: vi.fn(() => '/dashboard'),
    useRouter: vi.fn(() => ({ push: navMocks.push, replace: navMocks.replace })),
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
    useQueryClient: vi.fn(() => ({ invalidateQueries: navMocks.invalidateQueries })),
}));

vi.mock('@/components/work-log/user-dialog', () => ({
    UserCreateWorkLogDialog: ({ open, onLogUpdate }: { open?: boolean; onLogUpdate?: () => void }) =>
        open ? (
            <div data-testid="worker-create-dialog">
                <button type="button" data-testid="worker-create-save" onClick={() => onLogUpdate?.()}>
                    Guardar worker
                </button>
            </div>
        ) : null,
}));

vi.mock('@/components/work-log/manager-add-log-dialog', () => ({
    ManagerAddWorkLogDialog: ({ open, onSuccess }: { open?: boolean; onSuccess?: () => void }) =>
        open ? (
            <div data-testid="manager-create-dialog">
                <button type="button" data-testid="manager-create-save" onClick={() => onSuccess?.()}>
                    Guardar manager
                </button>
            </div>
        ) : null,
}));

vi.mock('@/components/auth/scope-selection-dialog', () => ({
    ScopeSelectionDialog: () => <div data-testid="scope-dialog" />,
}));

vi.mock('@/components/support/support-report-context', () => ({
    useSupportReport: () => ({ openSupportReport: vi.fn() }),
}));

vi.mock('@/components/ui/sidebar', () => ({
    SidebarProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
    // Issue #493: el mock pinta los enlaces de navGroups para comprobar la navegacion de escritorio.
    Sidebar: ({ navGroups = [] }: { navGroups?: Array<{ items: Array<{ href: string; label: string }> }> }) => (
        <aside data-testid="sidebar">
            {navGroups.flatMap((group) => group.items).map((item) => (
                <a key={item.href} href={item.href}>
                    {item.label}
                </a>
            ))}
        </aside>
    ),
}));

vi.mock('@/components/help/help-button', () => ({
    HelpButton: () => <button type="button" data-testid="help-button" />,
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
        vi.mocked(usePathname).mockReturnValue('/dashboard');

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

    // Issue #559: en movil HelpButton solo llega a traves de la cabecera, en una unica instancia.
    it('en modo movil HelpButton aparece una sola vez, dentro de la cabecera', () => {
        vi.mocked(useMobileLayout).mockReturnValue(true);

        render(
            <AppLayout>
                <div>Contenido</div>
            </AppLayout>
        );

        const helpButtons = screen.getAllByTestId('help-button');
        expect(helpButtons).toHaveLength(1);
        expect(helpButtons[0].closest('header')).not.toBeNull();
    });

    // Issue #559: en escritorio HelpButton sigue en el shell, una vez y fuera de la cabecera.
    it('en modo no movil HelpButton aparece una vez y fuera de la cabecera', () => {
        vi.mocked(useMobileLayout).mockReturnValue(false);

        render(
            <AppLayout>
                <div>Contenido</div>
            </AppLayout>
        );

        const helpButtons = screen.getAllByTestId('help-button');
        expect(helpButtons).toHaveLength(1);
        expect(helpButtons[0].closest('header')).toBeNull();
    });
});

// Issue #493: entrada "Mis tarifas" (/my-rates) en el menu de worker y manager, sidebar y hoja Mas.
describe('Navegacion: Mis tarifas (#493)', () => {
    const MY_RATES_LABEL = 'Mis tarifas';
    const MY_RATES_HREF = '/my-rates';

    const setAuthUser = (overrides: Record<string, unknown>) => {
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'u1',
                email: 'trabajador@example.test',
                role: 'user',
                firstName: 'Ana',
                isPlatformAdmin: false,
                activeCompanyId: 'c1',
                ...overrides,
            },
            loading: false,
            logout: vi.fn(),
            stopImpersonation: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);
    };

    beforeEach(() => {
        vi.clearAllMocks();
        vi.mocked(usePathname).mockReturnValue('/dashboard');
        vi.mocked(useQuery).mockReturnValue({
            data: [{ id: 'c1', name: 'Escuela' }],
            isLoading: false,
        } as unknown as UseQueryResult<unknown, unknown>);
        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: false,
            hasModule: () => false,
        } as unknown as ReturnType<typeof useModules>);
    });

    // R-ACC-70, R-ACC-71: el worker ve la entrada en el sidebar de escritorio.
    it('worker ve Mis tarifas en el sidebar de escritorio', () => {
        vi.mocked(useMobileLayout).mockReturnValue(false);
        setAuthUser({ activeRole: 'worker' });

        render(<AppLayout><div>Contenido</div></AppLayout>);

        const link = within(screen.getByTestId('sidebar')).getByRole('link', { name: MY_RATES_LABEL });
        expect(link).toHaveAttribute('href', MY_RATES_HREF);
    });

    // Contrato 3: manager tambien ve la entrada.
    it('manager ve Mis tarifas en el sidebar de escritorio', () => {
        vi.mocked(useMobileLayout).mockReturnValue(false);
        setAuthUser({ activeRole: 'manager' });

        render(<AppLayout><div>Contenido</div></AppLayout>);

        const link = within(screen.getByTestId('sidebar')).getByRole('link', { name: MY_RATES_LABEL });
        expect(link).toHaveAttribute('href', MY_RATES_HREF);
    });

    // Contrato 3: platform admin con activeRole worker tambien la ve.
    it('platform admin con activeRole worker ve Mis tarifas', () => {
        vi.mocked(useMobileLayout).mockReturnValue(false);
        setAuthUser({ isPlatformAdmin: true, activeRole: 'worker' });

        render(<AppLayout><div>Contenido</div></AppLayout>);

        expect(within(screen.getByTestId('sidebar')).getByRole('link', { name: MY_RATES_LABEL })).toHaveAttribute('href', MY_RATES_HREF);
    });

    // Contrato 3: sin activeRole (platform admin en plataforma) no aparece.
    it('platform admin sin activeRole no ve Mis tarifas', () => {
        vi.mocked(useMobileLayout).mockReturnValue(false);
        setAuthUser({ isPlatformAdmin: true, activeRole: undefined });

        render(<AppLayout><div>Contenido</div></AppLayout>);

        expect(within(screen.getByTestId('sidebar')).queryByRole('link', { name: MY_RATES_LABEL })).not.toBeInTheDocument();
    });

    // Contrato 3: en movil la entrada va en la hoja Mas, no en la barra inferior.
    it('en movil worker la entrada esta en la hoja Mas y no en la barra inferior', () => {
        vi.mocked(useMobileLayout).mockReturnValue(true);
        setAuthUser({ activeRole: 'worker' });

        render(<AppLayout><div>Contenido</div></AppLayout>);

        const bottomNav = document.querySelector('nav[aria-label="Navegación principal"]') as HTMLElement;
        expect(bottomNav).toBeInTheDocument();
        expect(within(bottomNav).queryByRole('link', { name: MY_RATES_LABEL })).not.toBeInTheDocument();

        fireEvent.click(screen.getByRole('button', { name: 'Más' }));
        expect(screen.getByRole('link', { name: MY_RATES_LABEL })).toHaveAttribute('href', MY_RATES_HREF);
    });

    // Contrato 3: en movil el manager tambien la ve en la hoja Mas.
    it('en movil manager la entrada esta en la hoja Mas', () => {
        vi.mocked(useMobileLayout).mockReturnValue(true);
        setAuthUser({ activeRole: 'manager' });

        render(<AppLayout><div>Contenido</div></AppLayout>);

        fireEvent.click(screen.getByRole('button', { name: 'Más' }));
        expect(screen.getByRole('link', { name: MY_RATES_LABEL })).toHaveAttribute('href', MY_RATES_HREF);
    });

    // Contrato 3: sin activeRole tampoco aparece en la hoja Mas.
    it('en movil platform admin sin activeRole no ve Mis tarifas en la hoja Mas', () => {
        vi.mocked(useMobileLayout).mockReturnValue(true);
        setAuthUser({ isPlatformAdmin: true, activeRole: undefined });

        render(<AppLayout><div>Contenido</div></AppLayout>);

        fireEvent.click(screen.getByRole('button', { name: 'Más' }));
        expect(screen.queryByRole('link', { name: MY_RATES_LABEL })).not.toBeInTheDocument();
    });
});

type ViewportListener = (event?: unknown) => void;

interface FakeVisualViewport {
    height: number;
    offsetTop: number;
    addEventListener: ReturnType<typeof vi.fn>;
    removeEventListener: ReturnType<typeof vi.fn>;
    emit: (type: 'resize' | 'scroll') => void;
}

const createFakeVisualViewport = (height: number, offsetTop = 0): FakeVisualViewport => {
    const listeners = new Map<string, Set<ViewportListener>>();
    return {
        height,
        offsetTop,
        addEventListener: vi.fn((type: string, listener: ViewportListener) => {
            if (!listeners.has(type)) listeners.set(type, new Set());
            listeners.get(type)!.add(listener);
        }),
        removeEventListener: vi.fn((type: string, listener: ViewportListener) => {
            listeners.get(type)?.delete(listener);
        }),
        emit: (type) => {
            listeners.get(type)?.forEach((listener) => listener({ type }));
        },
    };
};

describe('Shell movil con teclado virtual (#337)', () => {
    const originalVisualViewport = window.visualViewport;
    const originalInnerHeight = window.innerHeight;
    let vv: FakeVisualViewport;
    let scrollToSpy: ReturnType<typeof vi.spyOn>;

    beforeEach(() => {
        vi.clearAllMocks();
        vi.mocked(usePathname).mockReturnValue('/dashboard');
        vi.mocked(useMobileLayout).mockReturnValue(true);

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

        Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: 800 });
        vv = createFakeVisualViewport(800, 0);
        Object.defineProperty(window, 'visualViewport', { configurable: true, writable: true, value: vv });
        scrollToSpy = vi.spyOn(window, 'scrollTo').mockImplementation(() => {});
    });

    afterEach(() => {
        scrollToSpy.mockRestore();
        Object.defineProperty(window, 'visualViewport', {
            configurable: true,
            writable: true,
            value: originalVisualViewport,
        });
        Object.defineProperty(window, 'innerHeight', {
            configurable: true,
            writable: true,
            value: originalInnerHeight,
        });
    });

    it('con teclado abierto fija el shell al viewport visual, mantiene cabecera y oculta barra y footer', () => {
        render(
            <AppLayout>
                <div>Contenido</div>
            </AppLayout>
        );

        act(() => {
            vv.height = 450;
            vv.offsetTop = 40;
            vv.emit('resize');
        });

        const shell = document.querySelector('[data-mobile-shell="true"]') as HTMLElement | null;
        expect(shell).not.toBeNull();
        expect(shell).toHaveClass('fixed', 'overflow-hidden', 'h-dvh');
        expect(shell!.style.height).toBe('450px');
        expect(shell!.style.top).toBe('40px');

        const header = document.querySelector('header');
        expect(header).toHaveClass('shrink-0');

        const main = document.querySelector('main');
        expect(main).toHaveClass('pb-0');
        expect(main).not.toHaveClass('pb-[calc(5rem+env(safe-area-inset-bottom))]');

        expect(document.querySelector('footer')).toBeNull();

        const nav = document.querySelector('nav[aria-label="Navegación principal"]');
        expect(nav).toHaveClass('hidden');
        expect(scrollToSpy).toHaveBeenCalledWith(0, 0);
    });

    it('en /help cede el alto disponible al chat sin calculo fijo de 12rem', () => {
        vi.mocked(usePathname).mockReturnValue('/help');

        render(
            <AppLayout>
                <div>Chat</div>
            </AppLayout>
        );

        const main = document.querySelector('main');
        expect(main).toHaveClass('overflow-hidden');

        const content = document.querySelector('[data-tutorial="content"]');
        expect(content).toHaveClass('flex', 'min-h-0', 'flex-col');
    });

    it('en formularios en pagina mantiene scroll interno y lleva al campo enfocado al abrirse el teclado', () => {
        vi.mocked(usePathname).mockReturnValue('/profile');

        render(
            <AppLayout>
                <form>
                    <input aria-label="Nombre" />
                </form>
            </AppLayout>
        );

        const main = document.querySelector('main');
        expect(main).toHaveClass('overflow-y-auto', 'overscroll-contain');

        const input = screen.getByRole('textbox', { name: 'Nombre' });
        const scrollIntoViewMock = vi.fn();
        input.scrollIntoView = scrollIntoViewMock;

        act(() => {
            input.focus();
            vv.height = 450;
            vv.offsetTop = 24;
            vv.emit('resize');
        });

        expect(scrollIntoViewMock).toHaveBeenCalledWith({ block: 'nearest' });
        expect(scrollToSpy).toHaveBeenCalledWith(0, 0);
    });

    it('en escritorio (/dashboard y /help) mantiene el comportamiento esperado sin regresiones', () => {
        vi.mocked(useMobileLayout).mockReturnValue(false);
        vi.mocked(usePathname).mockReturnValue('/dashboard');

        const { unmount } = render(
            <AppLayout>
                <div>Escritorio</div>
            </AppLayout>
        );

        expect(document.querySelector('[data-mobile-shell="true"]')).toBeNull();
        const dashboardMain = document.querySelector('main');
        expect(dashboardMain).not.toHaveClass('overflow-hidden');
        const dashboardRoot = dashboardMain?.parentElement;
        expect(dashboardRoot).toHaveClass('min-h-screen');
        expect(dashboardRoot).not.toHaveClass('h-dvh', 'overflow-hidden');
        expect(document.querySelector('footer')).toHaveClass('shrink-0');

        unmount();

        vi.mocked(usePathname).mockReturnValue('/help');
        render(
            <AppLayout>
                <div>Chat escritorio</div>
            </AppLayout>
        );

        const helpMain = document.querySelector('main');
        expect(helpMain).toHaveClass('min-h-0', 'overflow-hidden');
        const helpRoot = helpMain?.parentElement;
        expect(helpRoot).toHaveClass('h-dvh', 'overflow-hidden');
        expect(document.querySelector('[data-tutorial="content"]')).toHaveClass('flex', 'min-h-0', 'flex-col');
    });
});

describe('Shell movil: boton "+" sin navegar (#360)', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        vi.mocked(useMobileLayout).mockReturnValue(true);
        vi.mocked(useQuery).mockReturnValue({
            data: [{ id: 'c1', name: 'Escuela' }],
            isLoading: false,
        } as unknown as UseQueryResult<unknown, unknown>);
        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: false,
            hasModule: () => false,
        } as unknown as ReturnType<typeof useModules>);
    });

    it('en worker desde /dashboard el "+" abre el dialogo encima sin navegar e invalida workLogs al guardar', () => {
        vi.mocked(usePathname).mockReturnValue('/dashboard');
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

        render(
            <AppLayout>
                <div data-testid="page-bg">Inicio</div>
            </AppLayout>,
        );

        expect(screen.queryByTestId('worker-create-dialog')).not.toBeInTheDocument();

        fireEvent.click(screen.getByRole('button', { name: 'Añadir registro' }));

        expect(screen.getByTestId('worker-create-dialog')).toBeInTheDocument();
        expect(screen.getByTestId('page-bg')).toBeInTheDocument();
        expect(navMocks.push).not.toHaveBeenCalled();
        expect(navMocks.replace).not.toHaveBeenCalled();

        fireEvent.click(screen.getByTestId('worker-create-save'));
        expect(navMocks.invalidateQueries).toHaveBeenCalledWith({ queryKey: ['workLogs'] });
        expect(navMocks.invalidateQueries).toHaveBeenCalledWith({ queryKey: ['workLogSummary'] });
    });

    it('en manager desde /manager/dashboard el "+" abre el dialogo encima sin navegar e invalida queries al guardar', () => {
        vi.mocked(usePathname).mockReturnValue('/manager/dashboard');
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'u2',
                email: 'manager@example.test',
                role: 'user',
                firstName: 'Luis',
                isPlatformAdmin: false,
                activeRole: 'manager',
                activeCompanyId: 'c1',
            },
            loading: false,
            logout: vi.fn(),
            stopImpersonation: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);

        render(
            <AppLayout>
                <div data-testid="manager-bg">Dashboard</div>
            </AppLayout>,
        );

        expect(screen.queryByTestId('manager-create-dialog')).not.toBeInTheDocument();

        fireEvent.click(screen.getByRole('button', { name: 'Añadir registro' }));

        expect(screen.getByTestId('manager-create-dialog')).toBeInTheDocument();
        expect(screen.getByTestId('manager-bg')).toBeInTheDocument();
        expect(navMocks.push).not.toHaveBeenCalled();
        expect(navMocks.replace).not.toHaveBeenCalled();

        fireEvent.click(screen.getByTestId('manager-create-save'));
        expect(navMocks.invalidateQueries).toHaveBeenCalledWith({ queryKey: ['workLogs'] });
        expect(navMocks.invalidateQueries).toHaveBeenCalledWith({ queryKey: ['workLogsToday'] });
        expect(navMocks.invalidateQueries).toHaveBeenCalledWith({ queryKey: ['companyDashboardSummary'] });
        expect(navMocks.invalidateQueries).toHaveBeenCalledWith({ queryKey: ['companyWorkLogs'] });
    });
});

describe('Shell movil en /help con teclado en PWA iOS (#366)', () => {
    const originalVisualViewport = window.visualViewport;
    const originalInnerHeight = window.innerHeight;
    let vv: FakeVisualViewport;
    let scrollToSpy: ReturnType<typeof vi.spyOn>;

    beforeEach(() => {
        vi.clearAllMocks();
        vi.mocked(usePathname).mockReturnValue('/help');
        vi.mocked(useMobileLayout).mockReturnValue(true);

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

        Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: 844 });
        vv = createFakeVisualViewport(844, 0);
        Object.defineProperty(window, 'visualViewport', { configurable: true, writable: true, value: vv });
        scrollToSpy = vi.spyOn(window, 'scrollTo').mockImplementation(() => {});
    });

    afterEach(() => {
        scrollToSpy.mockRestore();
        document.documentElement.style.overflow = '';
        document.body.style.overflow = '';
        Object.defineProperty(window, 'visualViewport', {
            configurable: true,
            writable: true,
            value: originalVisualViewport,
        });
        Object.defineProperty(window, 'innerHeight', {
            configurable: true,
            writable: true,
            value: originalInnerHeight,
        });
    });

    it('detecta teclado en PWA iOS cuando innerHeight y visualViewport se encogen juntos y restaura al cerrar', () => {
        render(
            <AppLayout>
                <textarea aria-label="Pregunta" />
            </AppLayout>,
        );

        const shell = document.querySelector('[data-mobile-shell="true"]') as HTMLElement;
        expect(shell).toHaveClass('overscroll-none');
        expect(shell.style.height).toBe('');
        expect(shell.style.top).toBe('');
        expect(document.documentElement.style.overflow).toBe('hidden');
        expect(document.body.style.overflow).toBe('hidden');

        act(() => {
            Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: 480 });
            vv.height = 480;
            vv.offsetTop = 0;
            vv.emit('resize');
        });

        expect(shell.style.height).toBe('480px');
        expect(shell.style.top).toBe('0px');
        expect(document.querySelector('header')).toHaveClass('shrink-0');
        expect(document.querySelector('nav[aria-label="Navegación principal"]')).toHaveClass('hidden');
        expect(document.querySelector('footer')).toBeNull();

        const main = document.querySelector('main');
        expect(main).toHaveClass('pb-0', 'overflow-hidden');
        expect(document.querySelector('[data-tutorial="content"]')).toHaveClass('pb-2');

        act(() => {
            Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: 844 });
            vv.height = 844;
            vv.emit('resize');
        });

        expect(shell.style.height).toBe('');
        expect(shell.style.top).toBe('');
        expect(document.querySelector('nav[aria-label="Navegación principal"]')).not.toHaveClass('hidden');
        expect(document.querySelector('footer')).toHaveClass('shrink-0');
        expect(main).toHaveClass('pb-[calc(5rem+env(safe-area-inset-bottom))]');
    });

    it('en /help enfocar el textarea no dispara scrollIntoView y al desmontar restaura overflow', () => {
        const { unmount } = render(
            <AppLayout>
                <textarea aria-label="Pregunta" />
            </AppLayout>,
        );

        const textarea = screen.getByRole('textbox', { name: 'Pregunta' });
        const scrollIntoViewMock = vi.fn();
        textarea.scrollIntoView = scrollIntoViewMock;

        act(() => {
            textarea.focus();
            Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: 480 });
            vv.height = 480;
            vv.emit('resize');
        });

        expect(scrollIntoViewMock).not.toHaveBeenCalled();

        unmount();
        expect(document.documentElement.style.overflow).toBe('');
        expect(document.body.style.overflow).toBe('');
    });

    it('fuera de /help conserva height/top de visualViewport con teclado cerrado y sin overscroll-none', () => {
        vi.mocked(usePathname).mockReturnValue('/dashboard');

        render(
            <AppLayout>
                <div>Dashboard</div>
            </AppLayout>,
        );

        const shell = document.querySelector('[data-mobile-shell="true"]') as HTMLElement;
        expect(shell).not.toHaveClass('overscroll-none');
        expect(shell.style.height).toBe('844px');
        expect(shell.style.top).toBe('0px');
    });

    it('restablece window.scrollTo(0, 0) tambien al cerrar el teclado si quedo desplazamiento residual', () => {
        const originalScrollY = window.scrollY;
        Object.defineProperty(window, 'scrollY', { configurable: true, writable: true, value: 0 });

        try {
            render(
                <AppLayout>
                    <textarea aria-label="Pregunta" />
                </AppLayout>,
            );

            act(() => {
                Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: 480 });
                vv.height = 480;
                vv.emit('resize');
            });

            scrollToSpy.mockClear();
            Object.defineProperty(window, 'scrollY', { configurable: true, writable: true, value: 48 });

            act(() => {
                Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: 844 });
                vv.height = 844;
                vv.emit('resize');
            });

            expect(scrollToSpy).toHaveBeenCalledWith(0, 0);
        } finally {
            Object.defineProperty(window, 'scrollY', {
                configurable: true,
                writable: true,
                value: originalScrollY,
            });
        }
    });
});

describe('Shell movil en horizontal de telefono (#562)', () => {
    const originalVisualViewport = window.visualViewport;
    const originalInnerHeight = window.innerHeight;
    let vv: FakeVisualViewport;

    beforeEach(() => {
        vi.clearAllMocks();
        vi.mocked(usePathname).mockReturnValue('/dashboard');
        vi.mocked(useMobileLayout).mockReturnValue(true);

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

        // La altura base debe coincidir con la del visualViewport; si no, se detecta teclado abierto.
        Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: 390 });
        vv = createFakeVisualViewport(390, 0);
        Object.defineProperty(window, 'visualViewport', { configurable: true, writable: true, value: vv });
    });

    afterEach(() => {
        Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: originalInnerHeight });
        Object.defineProperty(window, 'visualViewport', {
            configurable: true,
            writable: true,
            value: originalVisualViewport,
        });
    });

    it('con teclado cerrado el main reserva el alto de la barra compacta en horizontal', () => {
        // #562: en 844x390 la barra mide 3.5rem; el main debe dejar ese hueco y el safe-area inferior
        render(
            <AppLayout>
                <div>Contenido</div>
            </AppLayout>
        );

        const main = document.querySelector('[data-mobile-shell="true"] main');
        expect(main).toHaveClass('landscape:pb-[calc(3.5rem+env(safe-area-inset-bottom))]');
    });

    it('con teclado abierto el main no reserva el hueco de la barra en horizontal', () => {
        // #562: con el teclado abierto la barra se oculta y el main va sin padding inferior
        render(
            <AppLayout>
                <div>Contenido</div>
            </AppLayout>
        );

        act(() => {
            vv.height = 200;
            vv.offsetTop = 0;
            vv.emit('resize');
        });

        const main = document.querySelector('[data-mobile-shell="true"] main');
        expect(main).toHaveClass('pb-0');
        expect(main).not.toHaveClass('landscape:pb-[calc(3.5rem+env(safe-area-inset-bottom))]');
    });

    it('en horizontal el shell movil no renderiza el menu lateral de escritorio', () => {
        // #562: el telefono horizontal usa el shell movil, no el Sidebar
        render(
            <AppLayout>
                <div>Contenido</div>
            </AppLayout>
        );

        expect(document.querySelector('[data-mobile-shell="true"]')).not.toBeNull();
        expect(screen.queryByTestId('sidebar')).not.toBeInTheDocument();
    });
});
