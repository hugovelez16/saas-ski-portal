import React from 'react';
import { render, screen, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import AppLayout from '@/app/(app)/layout';
import { useAuth } from '@/context/AuthContext';
import { useModules } from '@/hooks/useModules';
import { useQuery, UseQueryResult } from '@tanstack/react-query';
import { useSearchParams, usePathname, useRouter } from 'next/navigation';

// Mock Next.js Navigation
vi.mock('next/navigation', () => {
    const pushMock = vi.fn();
    return {
        usePathname: vi.fn(() => '/dashboard'),
        useRouter: vi.fn(() => ({
            push: pushMock,
        })),
        useSearchParams: vi.fn(() => ({
            get: vi.fn(() => null),
        })),
    };
});

// Mock Auth Context
vi.mock('@/context/AuthContext', () => ({
    useAuth: vi.fn(),
}));

// Mock Modules Hook
vi.mock('@/hooks/useModules', () => ({
    useModules: vi.fn(),
}));

// Mock React Query
vi.mock('@tanstack/react-query', () => ({
    useQuery: vi.fn(),
    useQueryClient: vi.fn(() => ({ invalidateQueries: vi.fn() })),
}));

// Mock ScopeSelectionDialog and Button to isolate Sidebar testing
vi.mock('@/components/auth/scope-selection-dialog', () => ({
    ScopeSelectionDialog: () => <div data-testid="scope-dialog" />,
}));

vi.mock('@/components/ui/button', () => ({
    Button: ({ children, ...props }: React.ComponentPropsWithoutRef<'button'>) => <button {...props}>{children}</button>,
}));

// Mock Framer Motion to avoid any animation related issues in jsdom
vi.mock('framer-motion', () => ({
    motion: {
        span: ({ children, ...props }: React.ComponentPropsWithoutRef<'span'>) => <span {...props}>{children}</span>,
        div: ({ children, ...props }: React.ComponentPropsWithoutRef<'div'>) => <div {...props}>{children}</div>,
        aside: ({ children, ...props }: React.ComponentPropsWithoutRef<'aside'>) => <aside {...props}>{children}</aside>,
    },
    AnimatePresence: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

describe('AppLayout Sidebar Integration for Platform Admin', () => {
    const mockCompanies = [
        { id: 'querkus-id', name: 'Querkus' },
        { id: 'surf-id', name: 'Surf in Comporta' }
    ];

    beforeEach(() => {
        vi.clearAllMocks();
        
        // Mock getMyCompanies query response
        vi.mocked(useQuery).mockReturnValue({
            data: mockCompanies,
            isLoading: false,
        } as unknown as UseQueryResult<unknown, unknown>);
    });

    it('Scenario 1: Platform Admin with NO company context should see Administration items', () => {
        // Mock user as Platform Admin with no active role or company
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'admin-id',
                email: 'hugo@vesotel.com',
                role: 'admin',
                isPlatformAdmin: true,
                activeRole: null,
                activeCompanyId: null,
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);

        // Mock empty modules since no company context
        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: false,
            hasModule: () => true,
        } as unknown as ReturnType<typeof useModules>);

        render(
            <AppLayout>
                <div>Content</div>
            </AppLayout>
        );

        // Should see Platform Administration section and its links
        expect(screen.getByText('Administración Plataforma')).toBeInTheDocument();
        expect(screen.getByText('Gestión de Empresas')).toBeInTheDocument();
        expect(screen.getByText('Usuarios')).toBeInTheDocument();
        expect(screen.getByText('Módulos')).toBeInTheDocument();
        expect(screen.getByText('Reportes de soporte')).toBeInTheDocument();
    });

    it('Scenario 2: Platform Admin in Querkus context (sin modulos activos) debe ver Facturación y NO Parte Diario ni Informes', () => {
        // Mock Search Params returning Querkus ID
        vi.mocked(useSearchParams).mockReturnValue({
            get: vi.fn((key) => key === 'companyId' ? 'querkus-id' : null),
        } as unknown as ReturnType<typeof useSearchParams>);

        // Mock user switched context to manager in Querkus
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'admin-id',
                email: 'hugo@vesotel.com',
                role: 'admin',
                isPlatformAdmin: true,
                activeRole: 'manager',
                activeCompanyId: 'querkus-id',
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);

        // Sin modulos contratados en Querkus: Facturación sigue visible por ser basica
        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: false,
            hasModule: () => false,
        } as unknown as ReturnType<typeof useModules>);

        render(
            <AppLayout>
                <div>Content</div>
            </AppLayout>
        );

        // Group label should be active company name
        expect(screen.getByText('Querkus')).toBeInTheDocument();

        // Manager default items (incluye Facturación sin modulo billing)
        expect(screen.getByText('Dashboard')).toBeInTheDocument();
        expect(screen.getByText('Calendario')).toBeInTheDocument();
        expect(screen.getByText('Usuarios')).toBeInTheDocument();
        expect(screen.getByText('Turnos')).toBeInTheDocument();
        expect(screen.getByText('Facturación')).toBeInTheDocument();

        // Parte Diario and Informes should NOT be in the document
        expect(screen.queryByText('Parte Diario')).not.toBeInTheDocument();
        expect(screen.queryByText('Informes')).not.toBeInTheDocument();
    });

    it('Scenario 3: Platform Admin in Surf in Comporta context (all modules active) should see everything', () => {
        // Mock Search Params returning Surf in Comporta ID
        vi.mocked(useSearchParams).mockReturnValue({
            get: vi.fn((key) => key === 'companyId' ? 'surf-id' : null),
        } as unknown as ReturnType<typeof useSearchParams>);

        // Mock user switched context to manager in Surf in Comporta
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'admin-id',
                email: 'hugo@vesotel.com',
                role: 'admin',
                isPlatformAdmin: true,
                activeRole: 'manager',
                activeCompanyId: 'surf-id',
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);

        // Mock Surf in Comporta modules: reports y worker_daily_report activos
        vi.mocked(useModules).mockReturnValue({
            modules: [
                { id: 'm-reports', codeName: 'reports', name: 'Informes', isActive: true },
                { id: 'm-daily', codeName: 'worker_daily_report', name: 'Parte Diario', isActive: true }
            ],
            isLoading: false,
            hasModule: () => true,
        } as unknown as ReturnType<typeof useModules>);

        render(
            <AppLayout>
                <div>Content</div>
            </AppLayout>
        );

        // Group label should be active company name
        expect(screen.getByText('Surf in Comporta')).toBeInTheDocument();

        // Manager items
        expect(screen.getByText('Dashboard')).toBeInTheDocument();
        expect(screen.getByText('Calendario')).toBeInTheDocument();
        expect(screen.getByText('Usuarios')).toBeInTheDocument();
        expect(screen.getByText('Turnos')).toBeInTheDocument();

        // El parte diario del manager es la vista de día de su Calendario: no hay entrada propia
        expect(screen.queryByText('Parte Diario')).not.toBeInTheDocument();
        expect(screen.getByText('Facturación')).toBeInTheDocument();
        expect(screen.getByText('Informes')).toBeInTheDocument();
    });

    it('Manager regular sin modulos contratados ve Facturación y no ve Informes ni Parte Diario', () => {
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'manager-id',
                email: 'laura@vesotel.com',
                firstName: 'Laura',
                role: 'user',
                isPlatformAdmin: false,
                activeRole: 'manager',
                activeCompanyId: 'querkus-id',
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);

        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: false,
            hasModule: () => false,
        } as unknown as ReturnType<typeof useModules>);

        render(
            <AppLayout>
                <div>Contenido manager</div>
            </AppLayout>
        );

        expect(screen.getByText('Facturación')).toBeInTheDocument();
        expect(screen.queryByText('Parte Diario')).not.toBeInTheDocument();
        expect(screen.queryByText('Informes')).not.toBeInTheDocument();
    });

    it('Worker regular sin modulo reports no ve Facturación pero si Informes Personales', () => {
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'worker-id',
                email: 'ana@vesotel.com',
                firstName: 'Ana',
                role: 'user',
                isPlatformAdmin: false,
                activeRole: 'worker',
                activeCompanyId: 'querkus-id',
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);

        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: false,
            hasModule: () => false,
        } as unknown as ReturnType<typeof useModules>);

        render(
            <AppLayout>
                <div>Contenido worker</div>
            </AppLayout>
        );

        expect(screen.queryByText('Facturación')).not.toBeInTheDocument();
        expect(screen.getByText('Informes Personales')).toBeInTheDocument();
    });

    // #491: el menu del trabajador usa "Inicio" para el panel; el del gestor conserva "Dashboard".
    it('#491 worker ve "Inicio" en el menu y no "Dashboard"', () => {
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'worker-id',
                email: 'ana@vesotel.com',
                firstName: 'Ana',
                role: 'user',
                isPlatformAdmin: false,
                activeRole: 'worker',
                activeCompanyId: 'querkus-id',
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);

        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: false,
            hasModule: () => false,
        } as unknown as ReturnType<typeof useModules>);

        render(
            <AppLayout>
                <div>Contenido worker</div>
            </AppLayout>
        );

        expect(screen.getAllByText('Inicio').length).toBeGreaterThan(0);
        expect(screen.queryByText('Dashboard')).not.toBeInTheDocument();
    });

    // #643: el pie (footer) desaparece en escritorio; la version vive en la entrada Novedades del sidebar.
    it('no renderiza pie (footer) en el layout operativo y la version va en la entrada Novedades del sidebar', () => {
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'worker-id',
                email: 'ana@vesotel.com',
                firstName: 'Ana',
                role: 'worker',
                isPlatformAdmin: false,
                activeRole: 'worker',
                activeCompanyId: 'querkus-id',
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);

        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: false,
            hasModule: () => false,
        } as unknown as ReturnType<typeof useModules>);

        render(
            <AppLayout>
                <div>Contenido operativo</div>
            </AppLayout>
        );

        expect(screen.queryByRole('navigation', { name: 'Información legal' })).not.toBeInTheDocument();
        // #643: el pie no existe; el unico app-version es el de la entrada Novedades del sidebar.
        expect(document.querySelector('footer')).toBeNull();
        const entradaNovedades = screen.getByRole('button', { name: /^Novedades, versión / });
        expect(within(entradaNovedades).getByTestId('app-version')).toBeInTheDocument();

        const legalLink = screen.getByRole('link', { name: 'Información legal' });
        expect(legalLink).toHaveAttribute('href', '/aviso-legal');
    });
});

describe('AppLayout: sin entrada Ayuda en el sidebar (#310, retira la entrada de #254)', () => {
    beforeEach(() => {
        vi.clearAllMocks();

        vi.mocked(useQuery).mockReturnValue({
            data: [{ id: 'querkus-id', name: 'Querkus' }],
            isLoading: false,
        } as unknown as UseQueryResult<unknown, unknown>);

        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: false,
            hasModule: () => false,
        } as unknown as ReturnType<typeof useModules>);
    });

    // #310: el worker no ve enlace Ayuda en el sidebar (la ayuda se abre desde el boton flotante)
    it('worker no ve el enlace Ayuda en el sidebar', () => {
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'worker-id',
                email: 'ana@vesotel.com',
                firstName: 'Ana',
                role: 'user',
                isPlatformAdmin: false,
                activeRole: 'worker',
                activeCompanyId: 'querkus-id',
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);

        render(
            <AppLayout>
                <div>Contenido worker</div>
            </AppLayout>
        );

        expect(screen.queryByRole('link', { name: 'Ayuda' })).toBeNull();
    });

    // #310: el manager no ve enlace Ayuda en el sidebar
    it('manager no ve el enlace Ayuda en el sidebar', () => {
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'manager-id',
                email: 'laura@vesotel.com',
                firstName: 'Laura',
                role: 'user',
                isPlatformAdmin: false,
                activeRole: 'manager',
                activeCompanyId: 'querkus-id',
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);

        render(
            <AppLayout>
                <div>Contenido manager</div>
            </AppLayout>
        );

        expect(screen.queryByRole('link', { name: 'Ayuda' })).toBeNull();
    });

    // #310: el administrador de plataforma sin rol activo no ve enlace Ayuda en el sidebar
    it('administrador de plataforma sin rol activo no ve el enlace Ayuda en el sidebar', () => {
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'admin-id',
                email: 'hugo@vesotel.com',
                role: 'admin',
                isPlatformAdmin: true,
                activeRole: null,
                activeCompanyId: null,
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);

        render(
            <AppLayout>
                <div>Contenido admin</div>
            </AppLayout>
        );

        expect(screen.queryByRole('link', { name: 'Ayuda' })).toBeNull();
    });
});

// Issue #436: mientras se carga la sesion o los modulos, el layout muestra el splash y no el texto "Loading..."
describe('AppLayout: pantalla de carga (issue #436)', () => {
    const adminUser = {
        id: 'admin-id',
        email: 'a@b.c',
        role: 'admin',
        isPlatformAdmin: true,
        activeRole: null,
        activeCompanyId: null,
    };

    beforeEach(() => {
        vi.clearAllMocks();
        vi.mocked(useQuery).mockReturnValue({
            data: [],
            isLoading: false,
        } as unknown as UseQueryResult<unknown, unknown>);
    });

    it('con la sesion cargando muestra el splash con role status y sin Loading', () => {
        vi.mocked(useAuth).mockReturnValue({
            user: null,
            loading: true,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);
        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: false,
            hasModule: () => true,
        } as unknown as ReturnType<typeof useModules>);

        render(
            <AppLayout>
                <div>Contenido protegido</div>
            </AppLayout>
        );

        expect(screen.getByRole('status')).toHaveTextContent('Cargando');
        expect(screen.queryByText('Loading...')).toBeNull();
        expect(screen.queryByText('Contenido protegido')).toBeNull();
    });

    it('con los modulos cargando muestra el splash con role status y sin Loading', () => {
        vi.mocked(useAuth).mockReturnValue({
            user: adminUser,
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);
        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: true,
            hasModule: () => true,
        } as unknown as ReturnType<typeof useModules>);

        render(
            <AppLayout>
                <div>Contenido protegido</div>
            </AppLayout>
        );

        expect(screen.getByRole('status')).toHaveTextContent('Cargando');
        expect(screen.queryByText('Loading...')).toBeNull();
        expect(screen.queryByText('Contenido protegido')).toBeNull();
    });
});

// #496 C: el menu separa el informe propio (worker, gratis) del informe de empresa (manager, con modulo reports).
describe('AppLayout: menu de informes por rol (#496 C)', () => {
    beforeEach(() => {
        vi.clearAllMocks();

        vi.mocked(useQuery).mockReturnValue({
            data: [{ id: 'comp-1', name: 'Escuela Norte' }],
            isLoading: false,
        } as unknown as UseQueryResult<unknown, unknown>);
    });

    // Busca un enlace del sidebar por nombre exacto y comprueba su href.
    function hasLink(name: string, href: string): boolean {
        return screen
            .queryAllByRole('link', { name })
            .some((link) => link.getAttribute('href') === href);
    }

    function setWorker(overrides: Record<string, unknown> = {}) {
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'worker-id',
                email: 'ana@test.com',
                firstName: 'Ana',
                role: 'user',
                isPlatformAdmin: false,
                activeRole: 'worker',
                activeCompanyId: 'comp-1',
                ...overrides,
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);
    }

    function setManager(modules: { codeName: string }[]) {
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'manager-id',
                email: 'laura@test.com',
                firstName: 'Laura',
                role: 'user',
                isPlatformAdmin: false,
                activeRole: 'manager',
                activeCompanyId: 'comp-1',
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);

        vi.mocked(useModules).mockReturnValue({
            modules: modules.map((m) => ({ id: `m-${m.codeName}`, ...m, name: m.codeName, isActive: true })),
            isLoading: false,
            hasModule: (code: string) => modules.some((m) => m.codeName === code),
        } as unknown as ReturnType<typeof useModules>);
    }

    function setWorkerModules(modules: { codeName: string }[]) {
        setWorker();
        vi.mocked(useModules).mockReturnValue({
            modules: modules.map((m) => ({ id: `m-${m.codeName}`, ...m, name: m.codeName, isActive: true })),
            isLoading: false,
            hasModule: (code: string) => modules.some((m) => m.codeName === code),
        } as unknown as ReturnType<typeof useModules>);
    }

    // #496 C: el worker ve siempre "Informes Personales" aunque no tenga modulos.
    it('worker sin modulos ve "Informes Personales" con href /reports', () => {
        setWorkerModules([]);

        render(
            <AppLayout>
                <div>Contenido worker</div>
            </AppLayout>
        );

        expect(hasLink('Informes Personales', '/reports')).toBe(true);
        expect(hasLink('Informes', '/manager/reports')).toBe(false);
    });

    // #496 C: el worker con modulo reports ve el mismo enlace, sin duplicarlo.
    it('worker con modulo reports ve un unico "Informes Personales" con href /reports', () => {
        setWorkerModules([{ codeName: 'reports' }]);

        render(
            <AppLayout>
                <div>Contenido worker</div>
            </AppLayout>
        );

        expect(screen.queryAllByRole('link', { name: 'Informes Personales' })).toHaveLength(1);
        expect(hasLink('Informes Personales', '/reports')).toBe(true);
        expect(hasLink('Informes', '/manager/reports')).toBe(false);
    });

    // #496 C: el usuario PA en contexto worker sigue el mismo criterio que un worker.
    it('plataforma admin en contexto worker ve "Informes Personales" con href /reports sin modulos', () => {
        setWorker({ role: 'admin', isPlatformAdmin: true });
        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: false,
            hasModule: () => false,
        } as unknown as ReturnType<typeof useModules>);

        render(
            <AppLayout>
                <div>Contenido worker</div>
            </AppLayout>
        );

        expect(hasLink('Informes Personales', '/reports')).toBe(true);
    });

    // #496 C: el gestor ve "Informes" apuntando a /manager/reports cuando tiene el modulo.
    it('manager con modulo reports ve "Informes" con href /manager/reports', () => {
        setManager([{ codeName: 'reports' }]);

        render(
            <AppLayout>
                <div>Contenido manager</div>
            </AppLayout>
        );

        expect(hasLink('Informes', '/manager/reports')).toBe(true);
        expect(hasLink('Informes Personales', '/reports')).toBe(false);
    });

    // #496 C: sin modulo reports el gestor no ve ningun enlace de informes.
    it('manager sin modulo reports no ve enlace a /manager/reports ni a /reports', () => {
        setManager([]);

        render(
            <AppLayout>
                <div>Contenido manager</div>
            </AppLayout>
        );

        expect(hasLink('Informes', '/manager/reports')).toBe(false);
        expect(hasLink('Informes Personales', '/reports')).toBe(false);
    });
});

// #535: con mustChangePassword la API responde 403 a casi todo; el layout debe mostrar el formulario
// de cambio de contrasena aunque el usuario no tenga empresas cargadas (la pantalla "sin empresa" va despues).
describe('AppLayout: cambio de contrasena obligatorio (#535)', () => {
    const pushMock = vi.fn();

    function setWorkerMustChange() {
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'worker-id',
                email: 'ana@test.com',
                firstName: 'Ana',
                role: 'user',
                isPlatformAdmin: false,
                activeRole: 'worker',
                activeCompanyId: 'comp-1',
                mustChangePassword: true,
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);

        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: false,
            hasModule: () => false,
        } as unknown as ReturnType<typeof useModules>);
    }

    beforeEach(() => {
        vi.clearAllMocks();
        pushMock.mockClear();
        vi.mocked(useRouter).mockReturnValue({ push: pushMock } as unknown as ReturnType<typeof useRouter>);
        // Sin empresas cargadas: la query de myCompanies no devuelve datos
        vi.mocked(useQuery).mockReturnValue({
            data: undefined,
            isLoading: false,
        } as unknown as UseQueryResult<unknown, unknown>);
    });

    afterEach(() => {
        vi.mocked(usePathname).mockReturnValue('/dashboard');
    });

    // #535: en /force-change-password se muestra el formulario aunque no haya empresas
    it('en /force-change-password renderiza el children y no la pantalla de sin empresa', () => {
        vi.mocked(usePathname).mockReturnValue('/force-change-password');
        setWorkerMustChange();

        render(
            <AppLayout>
                <div>Formulario de cambio</div>
            </AppLayout>
        );

        expect(screen.getByText('Formulario de cambio')).toBeInTheDocument();
        expect(screen.queryByText('No estás vinculado a ninguna empresa')).not.toBeInTheDocument();
    });

    // #535: fuera de /force-change-password se redirige al formulario y no se muestra contenido protegido
    it('en /dashboard redirige a /force-change-password y muestra el splash sin children', () => {
        vi.mocked(usePathname).mockReturnValue('/dashboard');
        setWorkerMustChange();

        render(
            <AppLayout>
                <div>Contenido protegido</div>
            </AppLayout>
        );

        expect(pushMock).toHaveBeenCalledWith('/force-change-password');
        expect(screen.queryByText('No estás vinculado a ninguna empresa')).not.toBeInTheDocument();
        expect(screen.queryByText('Contenido protegido')).not.toBeInTheDocument();
        expect(screen.getByRole('status')).toBeInTheDocument();
    });

    // #535: la query de empresas no se lanza mientras el usuario debe cambiar la contrasena
    it('la query myCompanies queda deshabilitada con mustChangePassword true y habilitada con false', () => {
        vi.mocked(usePathname).mockReturnValue('/dashboard');
        setWorkerMustChange();

        render(
            <AppLayout>
                <div>Contenido</div>
            </AppLayout>
        );

        expect(useQuery).toHaveBeenCalledWith(
            expect.objectContaining({ queryKey: ['myCompanies'], enabled: false })
        );

        vi.clearAllMocks();
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'worker-id',
                email: 'ana@test.com',
                firstName: 'Ana',
                role: 'user',
                isPlatformAdmin: false,
                activeRole: 'worker',
                activeCompanyId: 'comp-1',
                mustChangePassword: false,
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);
        vi.mocked(useQuery).mockReturnValue({
            data: [{ id: 'comp-1', name: 'Escuela Norte' }],
            isLoading: false,
        } as unknown as UseQueryResult<unknown, unknown>);

        render(
            <AppLayout>
                <div>Contenido</div>
            </AppLayout>
        );

        expect(useQuery).toHaveBeenCalledWith(
            expect.objectContaining({ queryKey: ['myCompanies'], enabled: true })
        );
    });

    // #535: tras cambiar la contrasena las empresas empiezan a cargar; no debe verse el aviso de sin empresa
    it('con las empresas cargando muestra el splash y no la pantalla de sin empresa', () => {
        setWorkerMustChange();
        const auth = vi.mocked(useAuth)();
        vi.mocked(useAuth).mockReturnValue({
            ...auth,
            user: { ...auth.user, mustChangePassword: false },
        } as unknown as ReturnType<typeof useAuth>);
        vi.mocked(useQuery).mockReturnValue({
            data: undefined,
            isLoading: true,
        } as unknown as UseQueryResult<unknown, unknown>);

        render(
            <AppLayout>
                <div>Contenido</div>
            </AppLayout>
        );

        expect(screen.getByRole('status')).toBeInTheDocument();
        expect(screen.queryByText('No estás vinculado a ninguna empresa')).not.toBeInTheDocument();
    });
});

// #588 (R-ACC-107): la suplantacion no obliga al cambio de contrasena del operador; el usuario suplantado
// con mustChangePassword ve la app normal. Solo la sesion propia (isImpersonated false) redirige.
describe('AppLayout: suplantacion y cambio de contrasena (#588)', () => {
    const pushMock = vi.fn();

    function setUser(overrides: Record<string, unknown>) {
        vi.mocked(useAuth).mockReturnValue({
            user: {
                id: 'worker-id',
                email: 'ana@test.com',
                firstName: 'Ana',
                role: 'user',
                isPlatformAdmin: false,
                activeRole: 'worker',
                activeCompanyId: 'comp-1',
                mustChangePassword: true,
                ...overrides,
            },
            loading: false,
            logout: vi.fn(),
        } as unknown as ReturnType<typeof useAuth>);

        vi.mocked(useModules).mockReturnValue({
            modules: [],
            isLoading: false,
            hasModule: () => true,
        } as unknown as ReturnType<typeof useModules>);
    }

    beforeEach(() => {
        vi.clearAllMocks();
        pushMock.mockClear();
        vi.mocked(usePathname).mockReturnValue('/dashboard');
        vi.mocked(useRouter).mockReturnValue({ push: pushMock } as unknown as ReturnType<typeof useRouter>);
    });

    afterEach(() => {
        vi.mocked(usePathname).mockReturnValue('/dashboard');
    });

    // #588: suplantado con mustChangePassword no se redirige a /force-change-password y carga las empresas
    it('usuario no admin suplantado con mustChangePassword en /dashboard no redirige y muestra el contenido', () => {
        setUser({ isImpersonated: true });
        vi.mocked(useQuery).mockReturnValue({
            data: [{ id: 'comp-1', name: 'Escuela Norte' }],
            isLoading: false,
        } as unknown as UseQueryResult<unknown, unknown>);

        render(
            <AppLayout>
                <div>Contenido del dashboard</div>
            </AppLayout>
        );

        expect(pushMock).not.toHaveBeenCalledWith('/force-change-password');
        expect(useQuery).toHaveBeenCalledWith(
            expect.objectContaining({ queryKey: ['myCompanies'], enabled: true })
        );
        expect(screen.getByText('Contenido del dashboard')).toBeInTheDocument();
    });

    // #588 regresion: la sesion propia (no suplantada) con mustChangePassword sigue redirigiendo
    it('sesion propia (isImpersonated false) con mustChangePassword en /dashboard redirige a /force-change-password', () => {
        setUser({ isImpersonated: false });
        vi.mocked(useQuery).mockReturnValue({
            data: undefined,
            isLoading: false,
        } as unknown as UseQueryResult<unknown, unknown>);

        render(
            <AppLayout>
                <div>Contenido protegido</div>
            </AppLayout>
        );

        expect(pushMock).toHaveBeenCalledWith('/force-change-password');
        expect(screen.queryByText('Contenido protegido')).not.toBeInTheDocument();
    });
});
