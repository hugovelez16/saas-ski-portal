import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import DashboardPage from '@/app/(app)/dashboard/page';
import { getCompany } from '@/lib/api/companies';
import { getWorkLogs, getWorkLogSummary } from '@/lib/api/v2/work-log-queries';

// Spec #822, seccion 5 (dashboard): boton "Hoy" junto a las flechas de mes; en movil h-11.

vi.mock('@/context/AuthContext', () => ({
    useAuth: () => ({
        user: { id: 'u-1', role: 'user', isPlatformAdmin: false, activeCompanyId: 'c-1', activeRole: 'worker' },
        loading: false,
    }),
}));

vi.mock('next/navigation', () => ({
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

vi.mock('@/hooks/use-mobile-layout', () => ({ useMobileLayout: () => true }));

vi.mock('@/lib/api', () => ({ default: {} }));

vi.mock('@/lib/api/companies', () => ({ getCompany: vi.fn() }));

vi.mock('@/lib/api/settings', () => ({ getUserRates: vi.fn().mockResolvedValue([]) }));

vi.mock('@/lib/api/v2/work-log-queries', () => ({
    getWorkLogs: vi.fn(),
    getWorkLogSummary: vi.fn(),
}));

vi.mock('@/lib/api/v2/work-logs', () => ({ deleteWorkLog: vi.fn() }));

vi.mock('@/components/work-log/user-dialog', () => ({ UserCreateWorkLogDialog: () => null }));
vi.mock('@/components/work-log/details-dialog', () => ({ WorkLogDetailsDialog: () => null }));
vi.mock('@/components/work-log/work-log-detail-sheet', () => ({ WorkLogDetailSheet: () => null }));
vi.mock('@/components/dashboard/overview-v2', () => ({ OverviewV3: () => null }));
vi.mock('@/components/dashboard/analytics-v2', () => ({ AnalyticsV2: () => null }));

const HOY = new Date(2027, 0, 6, 12);

beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(HOY);
    vi.mocked(getCompany).mockResolvedValue({ id: 'c-1', name: 'Escuela Norte', worklogDefinitions: {} } as any);
    vi.mocked(getWorkLogs).mockResolvedValue([]);
    vi.mocked(getWorkLogSummary).mockResolvedValue({ totals: {}, byType: [], byDay: [], byUser: [] } as any);
});

afterEach(() => {
    vi.useRealTimers();
});

describe('dashboard: boton Hoy', () => {
    it('vuelve al mes actual desde otro mes y ocupa h-11 en movil', async () => {
        const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        render(
            <QueryClientProvider client={client}>
                <DashboardPage />
            </QueryClientProvider>,
        );

        fireEvent.click(screen.getByTitle('Mes anterior'));
        expect(screen.getByText("diciembre 2026")).toBeInTheDocument();

        const hoy = screen.getByTitle('Volver a hoy');
        expect(hoy).toHaveTextContent('Hoy');
        expect(hoy).toHaveClass('h-11');

        fireEvent.click(hoy);
        await waitFor(() => expect(screen.getByText('enero 2027')).toBeInTheDocument());
    });
});
