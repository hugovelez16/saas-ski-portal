import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import React from 'react';
import { render, screen, act, cleanup } from '@testing-library/react';
import ListPage from '@/app/(app)/list/page';
import api from '@/lib/api';
import { getCompany } from '@/lib/api/companies';
import type { Company } from '@/lib/types';

// Issue #491: formatos de /list en espanol.
// - Importes con formatCurrency ("20,00 €", espacio no separable), nunca "€20.00".
// - Tipo de turno con su label; sin label, la clave humanizada; nunca la clave cruda.
// - Cabecera de grupo por mes en espanol ("diciembre 2026").
// Los IDs se generan en cada ejecucion; ninguna credencial literal en este fichero.

const ids = vi.hoisted(() => ({
    user: crypto.randomUUID(),
    company: crypto.randomUUID(),
}));

const authState = vi.hoisted(() => ({
    current: { user: null as any, loading: false },
}));

const viewState = vi.hoisted(() => ({
    mobile: false,
    filterBar: null as null | { onFilterChange: (f: Record<string, any>) => void },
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

vi.mock('@/hooks/use-mobile-layout', () => ({
    useMobileLayout: () => viewState.mobile,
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
    usePermissions: () => ({
        isPlatformAdmin: false,
        isReadOnlyView: false,
        role: 'worker',
        isManaged: false,
        canCreateWorkLog: false,
        canEditWorkLog: () => false,
        canManageMembers: false,
        canInviteMembers: false,
        canToggleMemberStatus: () => false,
        canEditCompany: false,
        canEditRates: () => false,
        canEditWorklogDefinitions: false,
    }),
}));

vi.mock('@/components/work-log/details-dialog', () => ({
    WorkLogDetailsDialog: () => null,
}));

vi.mock('@/components/work-log/user-dialog', () => ({
    UserCreateWorkLogDialog: ({ children }: { children?: React.ReactNode }) => <>{children}</>,
}));

vi.mock('@/components/work-log/export-dialog', () => ({
    ExportLogsDialog: () => null,
}));

vi.mock('@/components/ui/filter-bar', () => ({
    FilterBar: (props: { onFilterChange: (f: Record<string, any>) => void }) => {
        viewState.filterBar = props;
        return <div data-testid="mock-filter-bar" />;
    },
}));

const mockedGet = vi.mocked(api.get);
const mockedGetCompany = vi.mocked(getCompany);

// Tipo sin label (clave humanizada) y tipo con label propio.
const makeCompany = (): Company =>
    ({
        id: ids.company,
        name: 'Escuela Nieve',
        isManaged: false,
        taxConfig: { social_security: 0, irpf_base: 0 },
        worklogDefinitions: {
            clases_surf: { unit: 'hours' },
            particular: { label: 'Clase particular', unit: 'hours' },
        },
        createdAt: '',
        updatedAt: '',
    }) as unknown as Company;

const apiLogs = [
    {
        id: crypto.randomUUID(),
        user_id: ids.user,
        company_id: ids.company,
        type: 'clases_surf',
        start_date: '2026-12-05',
        end_date: '2026-12-05',
        start_time: '09:00:00',
        end_time: '11:00:00',
        duration: 2,
        description: 'Turno de surf',
        net_amount: 20,
        gross_amount: 20,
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
        description: 'Turno particular',
        net_amount: 60,
        gross_amount: 60,
        extra_data: { datos: {}, opciones: {} },
    },
];

describe('Lista de turnos: formatos en espanol (#491)', () => {
    beforeEach(() => {
        viewState.mobile = false;
        viewState.filterBar = null;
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
        mockedGetCompany.mockResolvedValue(makeCompany());
        mockedGet.mockReset();
        mockedGet.mockResolvedValue({
            data: apiLogs,
            headers: { 'x-total-count': String(apiLogs.length) },
        } as any);
    });

    afterEach(() => {
        cleanup();
    });

    // R-TUR-13 / #491: el importe se muestra con formatCurrency ("20,00 €", NBSP antes del €).
    it('muestra el importe de escritorio como "20,00 €" con espacio no separable, nunca "€20.00"', async () => {
        render(<ListPage />);

        // Normalizador identidad: el de por defecto convierte el NBSP del DOM en espacio normal.
        expect(await screen.findByText('20,00\u00a0€', { normalizer: (text) => text })).toBeInTheDocument();
        expect(screen.getByText('60,00\u00a0€', { normalizer: (text) => text })).toBeInTheDocument();
        expect(screen.queryByText(/€\s?\d+\.\d{2}/)).toBeNull();
    });

    // #491: el tipo de turno se muestra con su label; sin label, la clave humanizada.
    it('muestra el tipo de turno sin label como "Clases surf" y nunca la clave "clases_surf"', async () => {
        render(<ListPage />);

        expect(await screen.findByText('Clases surf')).toBeInTheDocument();
        expect(screen.getByText('Clase particular')).toBeInTheDocument();
        expect(screen.queryByText('clases_surf')).toBeNull();
    });

    // #491: cabecera de grupo por mes en espanol.
    it('la cabecera de grupo por mes se muestra en espanol: "diciembre 2026"', async () => {
        render(<ListPage />);
        await screen.findByText('Turno de surf');

        act(() => {
            viewState.filterBar?.onFilterChange({ groupBy: 'month' });
        });

        expect(await screen.findByText('diciembre 2026')).toBeInTheDocument();
        expect(screen.queryByText('December 2026')).toBeNull();
    });

    // #491: vista movil, el tipo de turno usa el mismo label/humanizado que escritorio.
    it('en movil muestra el tipo de turno con su label y nunca la clave cruda', async () => {
        viewState.mobile = true;
        render(<ListPage />);

        // Cada tipo sale dos veces: en su chip de filtro y en la tarjeta del turno.
        expect(await screen.findAllByText('Clases surf')).toHaveLength(2);
        expect(screen.getAllByText('Clase particular')).toHaveLength(2);
        expect(screen.queryByText('clases_surf')).toBeNull();
    });
});
