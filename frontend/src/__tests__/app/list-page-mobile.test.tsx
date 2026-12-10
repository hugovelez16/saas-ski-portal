import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import ListPage from '@/app/(app)/list/page';
import api from '@/lib/api';
import { useMobileLayout } from '@/hooks/use-mobile-layout';
import { usePermissions } from '@/hooks/use-permissions';
import { getCompany } from '@/lib/api/companies';
import type { Company } from '@/lib/types';

const ids = vi.hoisted(() => ({
    user: crypto.randomUUID(),
    company: crypto.randomUUID(),
}));

const authState = vi.hoisted(() => ({
    current: { user: null as any, loading: false },
}));

vi.mock('@/hooks/use-mobile-layout', () => ({
    useMobileLayout: vi.fn(),
}));

vi.mock('@/context/AuthContext', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@/context/AuthContext')>()),
    useAuth: () => authState.current,
}));

vi.mock('next/navigation', () => ({
    useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
    usePathname: () => '/list',
    useSearchParams: () => new URLSearchParams(),
}));

vi.mock('@/lib/api', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@/lib/api')>()),
    default: {
        get: vi.fn(),
        post: vi.fn(),
        put: vi.fn(),
        patch: vi.fn(),
        delete: vi.fn(),
    },
}));

vi.mock('@/lib/api/settings', () => ({
    getUserRates: vi.fn().mockResolvedValue([]),
}));

vi.mock('@/lib/api/companies', () => ({
    getCompany: vi.fn(),
}));

vi.mock('@/hooks/use-permissions', () => ({
    usePermissions: vi.fn(),
}));

vi.mock('@/components/work-log/user-dialog', () => ({
    UserCreateWorkLogDialog: ({ children }: { children?: React.ReactNode }) => <>{children}</>,
}));

vi.mock('@/components/work-log/export-dialog', () => ({
    ExportLogsDialog: () => null,
}));

const mockedUseMobileLayout = vi.mocked(useMobileLayout);
const mockedUsePermissions = vi.mocked(usePermissions);
const mockedGetCompany = vi.mocked(getCompany);
const mockedGet = vi.mocked(api.get);

const makeCompany = (isManaged: boolean): Company =>
    ({
        id: ids.company,
        name: 'Escuela Nieve',
        isManaged,
        taxConfig: { social_security: 0, irpf_base: 0 },
        worklogDefinitions: {
            particular: { label: 'Clase particular', unit: 'hours' },
            tutorial: { label: 'Cursillo', unit: 'days' },
        },
        createdAt: '',
        updatedAt: '',
    }) as unknown as Company;

const sampleApiLogs = [
    {
        id: crypto.randomUUID(),
        user_id: ids.user,
        company_id: ids.company,
        type: 'particular',
        start_date: '2026-12-05',
        end_date: '2026-12-05',
        start_time: '09:00:00',
        end_time: '11:00:00',
        duration: 2,
        description: 'Turno primero',
        net_amount: 60,
        gross_amount: 60,
        extra_data: { datos: {}, opciones: {} },
    },
    {
        id: crypto.randomUUID(),
        user_id: ids.user,
        company_id: ids.company,
        type: 'tutorial',
        start_date: '2026-12-10',
        end_date: '2026-12-10',
        start_time: '10:00:00',
        end_time: '14:00:00',
        duration: 4,
        description: 'Turno segundo',
        net_amount: 120,
        gross_amount: 120,
        extra_data: { datos: {}, opciones: {} },
    },
    {
        id: crypto.randomUUID(),
        user_id: ids.user,
        company_id: ids.company,
        type: 'particular',
        start_date: '2026-12-15',
        end_date: '2026-12-15',
        start_time: '12:00:00',
        end_time: '14:00:00',
        duration: 2,
        description: 'Turno tercero',
        net_amount: 70,
        gross_amount: 70,
        extra_data: { datos: {}, opciones: {} },
    },
];

const makeWrapper = () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    function Wrapper({ children }: { children: React.ReactNode }) {
        return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
    }
    return Wrapper;
};

describe('ListPage en movil (#303)', () => {
    beforeEach(() => {
        mockedUseMobileLayout.mockReturnValue(true);
        authState.current = {
            user: {
                id: ids.user,
                activeCompanyId: ids.company,
                activeRole: 'worker',
                isPlatformAdmin: false,
                role: 'user',
            },
            loading: false,
        };
        mockedUsePermissions.mockReturnValue({
            isPlatformAdmin: false,
            isReadOnlyView: false,
            role: 'worker',
            isManaged: false,
            canCreateWorkLog: true,
            hasActiveWorkLogTypes: true,
            canEditWorkLog: () => true,
            canManageMembers: false,
            canInviteMembers: false,
            canToggleMemberStatus: () => false,
            canEditCompany: false,
            canEditRates: () => false,
        });
        mockedGetCompany.mockResolvedValue(makeCompany(false));
        mockedGet.mockResolvedValue({
            data: sampleApiLogs,
            headers: { 'x-total-count': String(sampleApiLogs.length) },
        } as any);
    });

    afterEach(() => {
        cleanup();
        vi.clearAllMocks();
    });

    it('renderiza turnos como WorkLogCard ordenados por fecha descendente, sin tabla y sin boton Add Work Log', async () => {
        const { container } = render(<ListPage />);

        const cards = await screen.findAllByRole('button', { name: /Turno / });
        expect(cards).toHaveLength(3);
        expect(cards[0].textContent).toContain('Turno tercero');
        expect(cards[1].textContent).toContain('Turno segundo');
        expect(cards[2].textContent).toContain('Turno primero');

        expect(screen.queryByRole('table')).toBeNull();
        expect(container.querySelector('table')).toBeNull();
        expect(screen.queryByRole('button', { name: /Add Work Log/i })).toBeNull();
        expect(screen.queryByText(/cobrado|pendiente|pagado/i)).toBeNull();
    });

    it('filtra por tipo con chips y permite volver a Todos', async () => {
        render(<ListPage />);

        await screen.findByRole('button', { name: /Turno primero/ });

        fireEvent.click(screen.getByRole('button', { name: 'Cursillo' }));
        expect(screen.getByRole('button', { name: /Turno segundo/ })).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: /Turno primero/ })).toBeNull();
        expect(screen.queryByRole('button', { name: /Turno tercero/ })).toBeNull();

        fireEvent.click(screen.getByRole('button', { name: 'Todos' }));
        expect(screen.getAllByRole('button', { name: /Turno / })).toHaveLength(3);
    });

    it('filtra por rango de fechas y limpia filtros', async () => {
        render(<ListPage />);

        await screen.findByRole('button', { name: /Turno primero/ });

        fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '2026-12-08' } });
        fireEvent.change(screen.getByLabelText('Hasta'), { target: { value: '2026-12-12' } });

        await waitFor(() => {
            expect(screen.getAllByRole('button', { name: /Turno / })).toHaveLength(1);
        });
        expect(screen.getByRole('button', { name: /Turno segundo/ })).toBeInTheDocument();

        fireEvent.click(screen.getByRole('button', { name: 'Limpiar filtros' }));
        expect(screen.getAllByRole('button', { name: /Turno / })).toHaveLength(3);
    });

    it('los inputs de fecha movil tienen clases de ancho acotado y el grid usa columnas minmax (#361)', async () => {
        // Issue #361: en iOS Safari los input type="date" se salen del grid de 2 columnas
        render(<ListPage />);

        await screen.findByRole('button', { name: /Turno primero/ });

        for (const label of ['Desde', 'Hasta']) {
            const input = screen.getByLabelText(label);
            for (const cls of ['min-h-11', 'w-full', 'min-w-0', 'max-w-full', 'appearance-none']) {
                expect(input).toHaveClass(cls);
            }
            // input -> label (flex) -> div grid
            const grid = input.parentElement?.parentElement;
            expect(grid).toHaveClass('grid-cols-[minmax(0,1fr)_minmax(0,1fr)]');
        }
    });

    it('al pulsar una tarjeta abre WorkLogDetailSheet y en gestionada oculta importes', async () => {
        mockedUsePermissions.mockReturnValue({
            isPlatformAdmin: false,
            isReadOnlyView: false,
            role: 'worker',
            isManaged: true,
            canCreateWorkLog: false,
            hasActiveWorkLogTypes: true,
            canEditWorkLog: () => false,
            canManageMembers: false,
            canInviteMembers: false,
            canToggleMemberStatus: () => false,
            canEditCompany: false,
            canEditRates: () => false,
        });
        mockedGetCompany.mockResolvedValue(makeCompany(true));

        render(<ListPage />);

        const card = await screen.findByRole('button', { name: /Turno tercero/ });
        fireEvent.click(card);

        expect(await screen.findByText('Detalle del turno')).toBeInTheDocument();
        expect(screen.queryByText(/€/)).toBeNull();
    });

    it('en escritorio mantiene la tabla y el boton Add Work Log', async () => {
        mockedUseMobileLayout.mockReturnValue(false);
        render(<ListPage />, { wrapper: makeWrapper() });

        expect(await screen.findByRole('table')).toBeInTheDocument();
        expect(screen.getByRole('button', { name: /Add Work Log/i })).toBeInTheDocument();
    });
});
