import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import React from 'react';
import { render, screen, cleanup } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import ManagerBillingPage from '@/app/(app)/manager/billing/BillingPageClient';

// Issue #491: la cabecera de periodo de Facturacion muestra el mes en espanol.
// Fecha fijada para que el mes actual sea diciembre de 2026.
// Los IDs se generan en cada ejecucion; ninguna credencial literal en este fichero.

const ids = vi.hoisted(() => ({ company: crypto.randomUUID() }));

vi.mock('@/context/AuthContext', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@/context/AuthContext')>()),
    useAuth: () => ({
        user: { id: crypto.randomUUID(), activeCompanyId: ids.company, activeRole: 'manager' },
        loading: false,
    }),
}));

vi.mock('@/lib/api/v2/work-log-queries', () => ({
    getBillingSummary: vi.fn().mockResolvedValue([]),
}));

vi.mock('@/lib/api/companies', () => ({
    getCompany: vi.fn().mockResolvedValue(null),
    getCompaniesDetailed: vi.fn().mockResolvedValue([]),
}));

vi.mock('@/components/manager/date-range-filter', () => ({
    DateRangeFilter: () => <div data-testid="date-range-filter" />,
}));

vi.mock('@/components/manager/billing-table', () => ({
    BillingTable: () => <div data-testid="billing-table" />,
}));

vi.mock('@/components/manager/usage-panel', () => ({
    UsagePanel: () => <div data-testid="usage-panel" />,
}));

describe('Facturacion: periodo en espanol (#491)', () => {
    beforeEach(() => {
        // Solo se fija la fecha; los timers reales siguen para react-query.
        vi.useFakeTimers({ toFake: ['Date'] });
        vi.setSystemTime(new Date('2026-12-26T10:00:00'));
    });

    afterEach(() => {
        vi.useRealTimers();
        cleanup();
    });

    // #491: el mes del periodo se formatea con locale es ("diciembre 2026", no "December 2026").
    it('muestra el mes del periodo como "diciembre 2026"', async () => {
        const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        render(
            <QueryClientProvider client={client}>
                <ManagerBillingPage />
            </QueryClientProvider>,
        );

        expect(await screen.findByText('diciembre 2026')).toBeInTheDocument();
        expect(screen.queryByText('December 2026')).toBeNull();
    });
});
