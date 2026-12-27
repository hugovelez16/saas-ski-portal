import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup, act } from '@testing-library/react';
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

const filterBarProps = vi.hoisted(() => ({
    current: null as null | { onFilterChange: (filters: Record<string, any>) => void },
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

vi.mock('@/components/ui/filter-bar', () => ({
    FilterBar: (props: { onFilterChange: (filters: Record<string, any>) => void }) => {
        filterBarProps.current = props;
        return <div data-testid="mock-filter-bar" />;
    },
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
        filterBarProps.current = null;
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
            canEditWorklogDefinitions: false,
            canRenameCompany: false,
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

    it('renderiza turnos como WorkLogCard ordenados por fecha descendente, sin tabla y sin boton Añadir registro', async () => {
        const { container } = render(<ListPage />);

        const cards = await screen.findAllByRole('button', { name: /Turno / });
        expect(cards).toHaveLength(3);
        expect(cards[0].textContent).toContain('Turno tercero');
        expect(cards[1].textContent).toContain('Turno segundo');
        expect(cards[2].textContent).toContain('Turno primero');

        expect(screen.queryByRole('table')).toBeNull();
        expect(container.querySelector('table')).toBeNull();
        expect(screen.queryByRole('button', { name: /Añadir registro/i })).toBeNull();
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
            // appearance: none ya no va en la clase: lo aplica la regla comun de globals.css (#615)
            for (const cls of ['min-h-11', 'w-full', 'min-w-0', 'max-w-full']) {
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
            canEditWorklogDefinitions: false,
            canRenameCompany: false,
        });
        mockedGetCompany.mockResolvedValue(makeCompany(true));

        render(<ListPage />);

        const card = await screen.findByRole('button', { name: /Turno tercero/ });
        fireEvent.click(card);

        expect(await screen.findByText('Detalle del turno')).toBeInTheDocument();
        expect(screen.queryByText(/€/)).toBeNull();
    });

    it('en escritorio mantiene la tabla y el boton Añadir registro', async () => {
        mockedUseMobileLayout.mockReturnValue(false);
        render(<ListPage />, { wrapper: makeWrapper() });

        expect(await screen.findByRole('table')).toBeInTheDocument();
        expect(screen.getByRole('button', { name: /Añadir registro/i })).toBeInTheDocument();
    });
});

describe('ListPage en movil: solape de fechas (R-TUR-23), tipos inactivos y cambio de empresa (#340)', () => {
    beforeEach(() => {
        filterBarProps.current = null;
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
            canEditWorklogDefinitions: false,
            canRenameCompany: false,
        });
    });

    afterEach(() => {
        cleanup();
        vi.clearAllMocks();
    });

    it('R-TUR-23: filtra por solape de fechas incluyendo turnos days que cruzan o tocan el rango, excluyendo contiguos/fuera y fixed sin horas', async () => {
        mockedGetCompany.mockResolvedValue({
            ...makeCompany(false),
            worklogDefinitions: {
                curso_dias: { label: 'Curso por dias', unit: 'days', is_active: true },
                guardia_fija: { label: 'Guardia fija', unit: 'fixed', is_active: true },
            },
        } as Company);

        const logs = [
            {
                id: crypto.randomUUID(),
                user_id: ids.user,
                company_id: ids.company,
                type: 'curso_dias',
                start_date: '2026-12-01',
                end_date: '2026-12-10',
                start_time: null,
                end_time: null,
                duration: 10,
                description: 'Cruza rango completo',
                net_amount: 500,
                gross_amount: 500,
                extra_data: { datos: {}, opciones: {} },
            },
            {
                id: crypto.randomUUID(),
                user_id: ids.user,
                company_id: ids.company,
                type: 'curso_dias',
                start_date: '2026-12-01',
                end_date: '2026-12-04',
                start_time: null,
                end_time: null,
                duration: 4,
                description: 'Toca limite izquierdo',
                net_amount: 200,
                gross_amount: 200,
                extra_data: { datos: {}, opciones: {} },
            },
            {
                id: crypto.randomUUID(),
                user_id: ids.user,
                company_id: ids.company,
                type: 'curso_dias',
                start_date: '2026-12-06',
                end_date: '2026-12-10',
                start_time: null,
                end_time: null,
                duration: 5,
                description: 'Toca limite derecho',
                net_amount: 250,
                gross_amount: 250,
                extra_data: { datos: {}, opciones: {} },
            },
            {
                id: crypto.randomUUID(),
                user_id: ids.user,
                company_id: ids.company,
                type: 'guardia_fija',
                start_date: '2026-12-05',
                end_date: '2026-12-05',
                start_time: null,
                end_time: null,
                duration: 1,
                description: 'Fijo dentro',
                net_amount: 90,
                gross_amount: 90,
                extra_data: { datos: {}, opciones: {} },
            },
            {
                id: crypto.randomUUID(),
                user_id: ids.user,
                company_id: ids.company,
                type: 'curso_dias',
                start_date: '2026-12-01',
                end_date: '2026-12-03',
                start_time: null,
                end_time: null,
                duration: 3,
                description: 'Termina antes',
                net_amount: 150,
                gross_amount: 150,
                extra_data: { datos: {}, opciones: {} },
            },
            {
                id: crypto.randomUUID(),
                user_id: ids.user,
                company_id: ids.company,
                type: 'curso_dias',
                start_date: '2026-12-07',
                end_date: '2026-12-10',
                start_time: null,
                end_time: null,
                duration: 4,
                description: 'Empieza despues',
                net_amount: 200,
                gross_amount: 200,
                extra_data: { datos: {}, opciones: {} },
            },
        ];

        mockedGet.mockResolvedValue({
            data: logs,
            headers: { 'x-total-count': String(logs.length) },
        } as any);

        render(<ListPage />);

        await screen.findByRole('button', { name: /Cruza rango completo/ });

        fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '2026-12-04' } });
        fireEvent.change(screen.getByLabelText('Hasta'), { target: { value: '2026-12-06' } });

        await waitFor(() => {
            expect(screen.queryByRole('button', { name: /Termina antes/ })).toBeNull();
        });
        expect(screen.getByRole('button', { name: /Cruza rango completo/ })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: /Toca limite izquierdo/ })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: /Toca limite derecho/ })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: /Fijo dentro/ })).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: /Empieza despues/ })).toBeNull();

        // Solo Desde = 2026-12-05 (sin Hasta)
        fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '2026-12-05' } });
        fireEvent.change(screen.getByLabelText('Hasta'), { target: { value: '' } });

        await waitFor(() => {
            expect(screen.queryByRole('button', { name: /Toca limite izquierdo/ })).toBeNull();
        });
        expect(screen.getByRole('button', { name: /Cruza rango completo/ })).toBeInTheDocument();

        // Solo Hasta = 2026-12-05 (sin Desde)
        fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '' } });
        fireEvent.change(screen.getByLabelText('Hasta'), { target: { value: '2026-12-05' } });

        await waitFor(() => {
            expect(screen.queryByRole('button', { name: /Toca limite derecho/ })).toBeNull();
        });
        expect(screen.getByRole('button', { name: /Cruza rango completo/ })).toBeInTheDocument();
    });

    it('oculta chips de tipos inactivos sin turnos y mantiene los inactivos con turnos historicos', async () => {
        mockedGetCompany.mockResolvedValue({
            ...makeCompany(false),
            worklogDefinitions: {
                curso_dias: { label: 'Curso por dias', unit: 'days', is_active: true },
                clase_antigua: { label: 'Clase antigua', unit: 'hours', is_active: false },
                guardia_antigua: { label: 'Guardia antigua', unit: 'fixed', is_active: false },
            },
        } as Company);

        const logs = [
            {
                id: crypto.randomUUID(),
                user_id: ids.user,
                company_id: ids.company,
                type: 'guardia_antigua',
                start_date: '2026-12-05',
                end_date: '2026-12-05',
                start_time: null,
                end_time: null,
                duration: 1,
                description: 'Turno historico',
                net_amount: 80,
                gross_amount: 80,
                extra_data: { datos: {}, opciones: {} },
            },
        ];

        mockedGet.mockResolvedValue({
            data: logs,
            headers: { 'x-total-count': String(logs.length) },
        } as any);

        render(<ListPage />);

        await screen.findByRole('button', { name: /Turno historico/ });

        expect(screen.getByRole('button', { name: 'Curso por dias' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Guardia antigua' })).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: 'Clase antigua' })).toBeNull();

        fireEvent.click(screen.getByRole('button', { name: 'Guardia antigua' }));
        expect(screen.getByRole('button', { name: /Turno historico/ })).toBeInTheDocument();
    });

    it('al cambiar de empresa resetea filtros moviles y no mezcla turnos ni chips', async () => {
        const companyAId = crypto.randomUUID();
        const companyBId = crypto.randomUUID();

        mockedGetCompany.mockImplementation(async (id: string) =>
            ({
                ...makeCompany(false),
                id,
                name: id === companyAId ? 'Escuela A' : 'Escuela B',
                worklogDefinitions:
                    id === companyAId
                        ? { clase_a: { label: 'Clase A', unit: 'hours', is_active: true } }
                        : { curso_b: { label: 'Curso B', unit: 'days', is_active: true } },
            }) as Company,
        );

        mockedGet.mockImplementation(async (_url, config?: any) => {
            const cid = config?.params?.company_id;
            if (cid === companyBId) {
                return {
                    data: [
                        {
                            id: crypto.randomUUID(),
                            user_id: ids.user,
                            company_id: companyBId,
                            type: 'curso_b',
                            start_date: '2026-12-08',
                            end_date: '2026-12-10',
                            start_time: null,
                            end_time: null,
                            duration: 3,
                            description: 'Turno B',
                            net_amount: 300,
                            gross_amount: 300,
                            extra_data: { datos: {}, opciones: {} },
                        },
                    ],
                    headers: { 'x-total-count': '1' },
                } as any;
            }
            return {
                data: [
                    {
                        id: crypto.randomUUID(),
                        user_id: ids.user,
                        company_id: companyAId,
                        type: 'clase_a',
                        start_date: '2026-12-05',
                        end_date: '2026-12-05',
                        start_time: '09:00:00',
                        end_time: '11:00:00',
                        duration: 2,
                        description: 'Turno A',
                        net_amount: 70,
                        gross_amount: 70,
                        extra_data: { datos: {}, opciones: {} },
                    },
                ],
                headers: { 'x-total-count': '1' },
            } as any;
        });

        authState.current = {
            ...authState.current,
            user: { ...authState.current.user, activeCompanyId: companyAId },
        };

        const { rerender } = render(<ListPage />);

        await screen.findByRole('button', { name: /Turno A/ });
        fireEvent.click(screen.getByRole('button', { name: 'Clase A' }));
        expect(screen.getByRole('button', { name: 'Clase A' })).toHaveAttribute('aria-pressed', 'true');

        authState.current = {
            ...authState.current,
            user: { ...authState.current.user, activeCompanyId: companyBId },
        };
        rerender(<ListPage />);

        expect(await screen.findByRole('button', { name: /Turno B/ })).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: /Turno A/ })).toBeNull();
        expect(screen.queryByRole('button', { name: 'Clase A' })).toBeNull();
        expect(screen.getByRole('button', { name: 'Curso B' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Todos' })).toHaveAttribute('aria-pressed', 'true');
    });

    it('en escritorio conserva el filtro por fecha de inicio y no ejecuta el reseteo movil al cambiar de empresa', async () => {
        mockedUseMobileLayout.mockReturnValue(false);

        const companyAId = crypto.randomUUID();
        const companyBId = crypto.randomUUID();

        mockedGetCompany.mockImplementation(async (id: string) =>
            ({
                ...makeCompany(false),
                id,
                worklogDefinitions: {
                    curso_dias: { label: 'Curso por dias', unit: 'days', is_active: true },
                },
            }) as Company,
        );

        mockedGet.mockImplementation(async (_url, config?: any) => {
            const cid = config?.params?.company_id;
            if (cid === companyBId) {
                return {
                    data: [
                        {
                            id: crypto.randomUUID(),
                            user_id: ids.user,
                            company_id: companyBId,
                            type: 'curso_dias',
                            start_date: '2026-12-08',
                            end_date: '2026-12-08',
                            start_time: null,
                            end_time: null,
                            duration: 1,
                            description: 'Mantener B',
                            net_amount: 100,
                            gross_amount: 100,
                            extra_data: { datos: {}, opciones: {} },
                        },
                        {
                            id: crypto.randomUUID(),
                            user_id: ids.user,
                            company_id: companyBId,
                            type: 'curso_dias',
                            start_date: '2026-12-09',
                            end_date: '2026-12-09',
                            start_time: null,
                            end_time: null,
                            duration: 1,
                            description: 'Descartar B',
                            net_amount: 100,
                            gross_amount: 100,
                            extra_data: { datos: {}, opciones: {} },
                        },
                    ],
                    headers: { 'x-total-count': '2' },
                } as any;
            }
            return {
                data: [
                    {
                        id: crypto.randomUUID(),
                        user_id: ids.user,
                        company_id: companyAId,
                        type: 'curso_dias',
                        start_date: '2026-12-01',
                        end_date: '2026-12-10',
                        start_time: null,
                        end_time: null,
                        duration: 10,
                        description: 'Cruza rango escritorio',
                        net_amount: 500,
                        gross_amount: 500,
                        extra_data: { datos: {}, opciones: {} },
                    },
                    {
                        id: crypto.randomUUID(),
                        user_id: ids.user,
                        company_id: companyAId,
                        type: 'curso_dias',
                        start_date: '2026-12-05',
                        end_date: '2026-12-05',
                        start_time: null,
                        end_time: null,
                        duration: 1,
                        description: 'Dentro escritorio',
                        net_amount: 100,
                        gross_amount: 100,
                        extra_data: { datos: {}, opciones: {} },
                    },
                ],
                headers: { 'x-total-count': '2' },
            } as any;
        });

        authState.current = {
            ...authState.current,
            user: { ...authState.current.user, activeCompanyId: companyAId },
        };

        const { rerender } = render(<ListPage />, { wrapper: makeWrapper() });

        expect(await screen.findByText('Cruza rango escritorio')).toBeInTheDocument();
        expect(screen.getByText('Dentro escritorio')).toBeInTheDocument();

        act(() => {
            filterBarProps.current?.onFilterChange({
                date: { from: new Date(2026, 11, 4), to: new Date(2026, 11, 6) },
            });
        });

        expect(screen.getByText('Dentro escritorio')).toBeInTheDocument();
        expect(screen.queryByText('Cruza rango escritorio')).toBeNull();

        act(() => {
            filterBarProps.current?.onFilterChange({ search: 'Mantener' });
        });

        authState.current = {
            ...authState.current,
            user: { ...authState.current.user, activeCompanyId: companyBId },
        };
        rerender(<ListPage />);

        expect(await screen.findByText('Mantener B')).toBeInTheDocument();
        expect(screen.queryByText('Descartar B')).toBeNull();
    });
});
