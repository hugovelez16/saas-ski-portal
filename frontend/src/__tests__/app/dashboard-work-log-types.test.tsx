import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { render, screen, waitFor, act } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import DashboardPage from '@/app/(app)/dashboard/page';
import { getCompany } from '@/lib/api/companies';

// Issue #338: el dashboard no ofrece alta de turno (boton "Añadir registro" ni el dialogo)
// si la empresa activa no tiene tipos de turno activos. R-EMP-41: tipos desactivados no salen.

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({
        user: { id: 'u-1', role: 'user', isPlatformAdmin: false, activeCompanyId: 'c-1', activeRole: 'worker' },
        loading: false,
    }),
}));

vi.mock('next/navigation', () => ({
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

vi.mock('@/hooks/use-mobile-layout', () => ({
    useMobileLayout: () => false,
}));

vi.mock('@/lib/api', () => ({ default: {} }));

vi.mock('@/lib/api/companies', () => ({
    getCompany: vi.fn(),
}));

vi.mock('@/lib/api/settings', () => ({
    getUserRates: vi.fn().mockResolvedValue([]),
}));

// Issue #339: la pagina tambien pide el resumen del mes (getWorkLogSummary).
vi.mock('@/lib/api/v2/work-log-queries', () => ({
    getWorkLogs: vi.fn().mockResolvedValue([]),
    getWorkLogSummary: vi.fn().mockResolvedValue(null),
}));

vi.mock('@/lib/api/v2/work-logs', () => ({
    deleteWorkLog: vi.fn(),
}));

// El dialogo real se sustituye: el test solo comprueba si el dashboard lo monta y si
// muestra su boton de cabecera. Sin hijos, imita el boton "Añadir registro" del original.
vi.mock('@/components/work-log/user-dialog', () => ({
    UserCreateWorkLogDialog: ({ children }: { children?: React.ReactNode }) => (
        <div data-testid="user-create-dialog">
            {children ?? <button type="button">Añadir registro</button>}
        </div>
    ),
}));

vi.mock('@/components/work-log/details-dialog', () => ({
    WorkLogDetailsDialog: () => null,
}));

vi.mock('@/components/work-log/work-log-detail-sheet', () => ({
    WorkLogDetailSheet: () => null,
}));

vi.mock('@/components/dashboard/overview-v2', () => ({
    OverviewV3: () => null,
}));

vi.mock('@/components/dashboard/analytics-v2', () => ({
    AnalyticsV2: () => null,
}));

const mockedGetCompany = vi.mocked(getCompany);

const companyWith = (worklogDefinitions: Record<string, any>) =>
    ({
        id: 'c-1',
        name: 'Escuela Norte',
        taxConfig: {},
        worklogDefinitions,
        createdAt: '',
        updatedAt: '',
    }) as any;

function renderPage() {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    return render(
        <QueryClientProvider client={queryClient}>
            <DashboardPage />
        </QueryClientProvider>,
    );
}

/** Deja que la consulta de empresa se resuelva antes de hacer las aserciones negativas. */
async function waitForCompanyLoaded() {
    await waitFor(() => expect(mockedGetCompany).toHaveBeenCalledWith('c-1'));
    await act(async () => {
        await new Promise((resolve) => setTimeout(resolve, 20));
    });
}

describe('Dashboard y alta de turno segun tipos activos (#338)', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    // #338: sin tipos activos no hay boton de alta ni se monta el dialogo
    it('sin tipos de turno activos no muestra "Añadir registro" ni monta el dialogo de alta', async () => {
        mockedGetCompany.mockResolvedValue(companyWith({}));
        renderPage();
        await waitForCompanyLoaded();

        expect(screen.queryByRole('button', { name: 'Añadir registro' })).not.toBeInTheDocument();
        expect(screen.queryByTestId('user-create-dialog')).not.toBeInTheDocument();
    });

    // #338: todas las definiciones inactivas equivale a no tener tipos
    it('con todas las definiciones inactivas no muestra "Añadir registro"', async () => {
        mockedGetCompany.mockResolvedValue(
            companyWith({ antiguo: { label: 'Antiguo', unit: 'hours', options: [], is_active: false } }),
        );
        renderPage();
        await waitForCompanyLoaded();

        expect(screen.queryByRole('button', { name: 'Añadir registro' })).not.toBeInTheDocument();
        expect(screen.queryByTestId('user-create-dialog')).not.toBeInTheDocument();
    });

    // Regresion: con un tipo activo el boton de alta sigue visible
    it('con un tipo de turno activo muestra "Añadir registro"', async () => {
        mockedGetCompany.mockResolvedValue(
            companyWith({ clase: { label: 'Clase particular', unit: 'hours', options: [], is_active: true } }),
        );
        renderPage();

        expect(await screen.findByRole('button', { name: 'Añadir registro' })).toBeInTheDocument();
        expect(screen.getAllByTestId('user-create-dialog').length).toBeGreaterThan(0);
    });
});
