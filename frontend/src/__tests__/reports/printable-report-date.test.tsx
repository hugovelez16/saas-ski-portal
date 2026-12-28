import { describe, it, expect } from 'vitest';
import React from 'react';
import { render, screen, within } from '@testing-library/react';
import { PrintableReport } from '@/components/reports/PrintableReport';
import type { WorkLog, WorkLogSummary } from '@/lib/types';

// Issue #653: en el informe, la celda Fecha de un turno que no es tutorial usa
// `log.date ?? log.startDate` (dd/MM/yy) y muestra "-" si no hay ninguna fecha.
// Los IDs se generan en cada ejecucion; sin credenciales literales.

const summary = {
    startDate: '2026-01-01',
    endDate: '2026-01-31',
    totals: {
        logsCount: 2,
        totalHours: 4,
        totalDays: 0,
        fixedCount: 0,
        totalNet: 100,
        totalGross: 120,
        uniqueDays: 1,
        activeUsers: 1,
    },
    byType: [{ type: 'hours', unit: 'hours', logsCount: 2, hours: 4, net: 100, gross: 120 }],
    byDay: [],
    byUser: [],
} as unknown as WorkLogSummary;

const baseLog = {
    userId: crypto.randomUUID(),
    companyId: crypto.randomUUID(),
    type: 'hours',
    endDate: '2026-01-05T16:00:00',
    duration: 4,
    netAmount: 50,
    grossAmount: 60,
    extraData: {},
    createdAt: '2026-01-10T12:00:00',
    updatedAt: '2026-01-10T12:00:00',
};

// Turno por horas sin `date` (API v2): solo startDate.
const logWithStartDate = {
    ...baseLog,
    id: crypto.randomUUID(),
    startDate: '2026-01-05T12:00:00',
    extraData: { client: 'Cliente con fecha' },
} as unknown as WorkLog;

// Turno sin ninguna fecha: sin date ni startDate.
const logWithoutDate = {
    ...baseLog,
    id: crypto.randomUUID(),
    startDate: undefined,
    extraData: { client: 'Cliente sin fecha' },
} as unknown as WorkLog;

function dateCellOf(clientText: string): HTMLElement {
    const row = screen.getByText(clientText).closest('tr');
    if (!row) throw new Error(`No se encontro la fila de ${clientText}`);
    return within(row).getAllByRole('cell')[0];
}

describe('PrintableReport: celda de fecha (Issue #653)', () => {
    it('muestra dd/MM/yy a partir de startDate cuando no hay date', () => {
        // Issue #653: turno por horas sin `date` -> "05/01/26".
        render(
            <PrintableReport
                workLogs={[logWithStartDate]}
                summary={summary}
                title="Informe de prueba"
                dateRange={{ from: new Date(2026, 0, 1), to: new Date(2026, 0, 31) }}
            />
        );
        expect(dateCellOf('Cliente con fecha').textContent).toBe('05/01/26');
    });

    it('muestra "-" en la celda de fecha cuando el turno no tiene ninguna fecha', () => {
        // Issue #653: sin date ni startDate -> "-".
        render(
            <PrintableReport
                workLogs={[logWithoutDate]}
                summary={summary}
                title="Informe de prueba"
                dateRange={{ from: new Date(2026, 0, 1), to: new Date(2026, 0, 31) }}
            />
        );
        expect(dateCellOf('Cliente sin fecha').textContent).toBe('-');
    });
});
