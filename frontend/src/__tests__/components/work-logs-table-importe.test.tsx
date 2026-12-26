import { describe, it, expect, vi } from 'vitest';
import React from 'react';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { WorkLogsTable } from '@/components/work-log/work-logs-table';
import type { WorkLog } from '@/lib/types';

const renderTable = (ui: React.ReactElement) => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
};

// Issue #491: la columna Importe de la tabla de turnos usa formatCurrency (es-ES).
// R-TUR-13: el importe del turno se muestra en euros con formato espanol.
// Los IDs se generan en cada ejecucion; ninguna credencial literal en este fichero.

vi.mock('@/context/AuthContext', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@/context/AuthContext')>()),
    useAuth: () => ({ user: { id: crypto.randomUUID(), activeCompanyId: crypto.randomUUID(), activeRole: 'worker' }, loading: false }),
}));

const makeLog = (overrides: Partial<WorkLog> & Record<string, unknown>): WorkLog =>
    ({
        id: crypto.randomUUID(),
        userId: crypto.randomUUID(),
        companyId: crypto.randomUUID(),
        type: 'particular',
        startDate: '2026-12-05',
        endDate: '2026-12-05',
        startTime: '09:00:00',
        endTime: '11:00:00',
        duration: 2,
        description: 'Turno de prueba',
        netAmount: 20,
        grossAmount: 20,
        extraData: { datos: {}, opciones: {} },
        ...overrides,
    }) as unknown as WorkLog;

describe('WorkLogsTable: importe en formato espanol (#491)', () => {
    // #491: importes con formatCurrency ("20,00 €", NBSP antes del símbolo), no "€20.00".
    it('muestra el importe del turno como "20,00 €" con espacio no separable', () => {
        renderTable(
            <WorkLogsTable
                data={[makeLog({ netAmount: 20, grossAmount: 20 })]}
                companies={[]}
                onUpdate={vi.fn()}
            />,
        );

        // Normalizador identidad: el de por defecto convierte el NBSP del DOM en espacio normal.
        expect(screen.getByText('20,00\u00a0€', { normalizer: (text) => text })).toBeInTheDocument();
        expect(screen.queryByText(/€20\.00/)).toBeNull();
    });

    // es-ES no agrupa los miles en numeros de 4 cifras: el separador aparece a partir de 5.
    it('formatea importes con miles y decimales en espanol: 12345.5 -> "12.345,50 €"', () => {
        renderTable(
            <WorkLogsTable
                data={[makeLog({ netAmount: 12345.5, grossAmount: 12345.5 })]}
                companies={[]}
                onUpdate={vi.fn()}
            />,
        );

        expect(screen.getByText('12.345,50\u00a0€', { normalizer: (text) => text })).toBeInTheDocument();
    });
});
