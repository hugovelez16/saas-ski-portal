import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import AppLayout from '@/app/(app)/layout';
import { useAuth } from '@/context/AuthContext';
import { useModules } from '@/hooks/useModules';
import { useQuery, UseQueryResult } from '@tanstack/react-query';

// Issue #98 (F3), criterio 6: la entrada "Avisos al equipo" del menu del manager
// solo aparece con el modulo push_notifications activo y rol manager o PA.

vi.mock('next/navigation', () => ({
    usePathname: vi.fn(() => '/dashboard'),
    useRouter: vi.fn(() => ({ push: vi.fn() })),
    useSearchParams: vi.fn(() => ({ get: vi.fn(() => null) })),
}));

vi.mock('@/context/AuthContext', () => ({
    useAuth: vi.fn(),
}));

vi.mock('@/hooks/useModules', () => ({
    useModules: vi.fn(),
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

vi.mock('framer-motion', () => ({
    motion: {
        span: ({ children, ...props }: React.ComponentPropsWithoutRef<'span'>) => <span {...props}>{children}</span>,
        div: ({ children, ...props }: React.ComponentPropsWithoutRef<'div'>) => <div {...props}>{children}</div>,
        aside: ({ children, ...props }: React.ComponentPropsWithoutRef<'aside'>) => <aside {...props}>{children}</aside>,
    },
    AnimatePresence: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

const EMPRESA_ID = 'empresa-1';
const ETIQUETA = 'Avisos al equipo';

function usuario(activeRole: 'manager' | 'worker', isPlatformAdmin = false) {
    return {
        id: 'usuario-1',
        email: 'manager@example.test',
        role: isPlatformAdmin ? 'admin' : 'user',
        isPlatformAdmin,
        activeRole,
        activeCompanyId: EMPRESA_ID,
    };
}

function configurar(
    user: ReturnType<typeof usuario>,
    codigosActivos: string[],
) {
    vi.mocked(useAuth).mockReturnValue({
        user,
        loading: false,
        logout: vi.fn(),
    } as unknown as ReturnType<typeof useAuth>);

    vi.mocked(useModules).mockReturnValue({
        modules: codigosActivos.map((codeName) => ({ codeName, isActive: true })),
        isLoading: false,
        hasModule: (codeName: string) => codigosActivos.includes(codeName),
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

describe('Menu del manager: entrada de avisos al equipo', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('muestra la entrada al manager con el modulo push_notifications activo, enlazada a /manager/notifications', () => {
        configurar(usuario('manager'), ['push_notifications']);

        renderLayout();

        const enlace = screen.getByText(ETIQUETA).closest('a');
        expect(enlace).toHaveAttribute('href', '/manager/notifications');
    });

    it('no muestra la entrada al manager si el modulo no esta activo', () => {
        configurar(usuario('manager'), []);

        renderLayout();

        expect(screen.queryByText(ETIQUETA)).not.toBeInTheDocument();
    });

    it('no muestra la entrada a un worker aunque el modulo este activo', () => {
        configurar(usuario('worker'), ['push_notifications']);

        renderLayout();

        expect(screen.queryByText(ETIQUETA)).not.toBeInTheDocument();
    });

    it('muestra la entrada al PA en contexto manager con el modulo activo', () => {
        configurar(usuario('manager', true), ['push_notifications']);

        renderLayout();

        expect(screen.getByText(ETIQUETA)).toBeInTheDocument();
    });
});
