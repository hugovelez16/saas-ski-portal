import { describe, it, expect } from 'vitest';
import { formatLogDate } from '@/lib/reports/report-types';
import type { WorkLog } from '@/lib/types';

// Issue #653: la fecha de un turno que NO es tutorial usa `log.date ?? log.startDate`,
// formato dd/MM/yy, y "-" si no hay ninguna. La API v2 no envia `date`, solo `startDate`.
// Horas al mediodia para que la fecha local no cambie con la zona horaria.

type LogDates = Pick<WorkLog, 'date' | 'startDate'>;

describe('formatLogDate (Issue #653)', () => {
    it('usa startDate cuando la API v2 no envia date', () => {
        // Issue #653: turno por horas sin `date`, solo startDate.
        const log = { startDate: '2026-01-05T12:00:00' } as unknown as LogDates;
        expect(formatLogDate(log)).toBe('05/01/26');
    });

    it('prioriza date sobre startDate cuando ambos estan presentes', () => {
        // Issue #653: log.date ?? log.startDate -> date tiene prioridad.
        const log = {
            date: '2026-02-10T12:00:00',
            startDate: '2026-01-05T12:00:00',
        } as unknown as LogDates;
        expect(formatLogDate(log)).toBe('10/02/26');
    });

    it('devuelve "-" cuando no hay ni date ni startDate', () => {
        // Issue #653: sin ninguna fecha, la celda muestra "-".
        const log = {} as unknown as LogDates;
        expect(formatLogDate(log)).toBe('-');
    });

    it('devuelve "-" cuando date y startDate son null', () => {
        // Issue #653: null en ambos campos equivale a no tener fecha.
        const log = { date: null, startDate: null } as unknown as LogDates;
        expect(formatLogDate(log)).toBe('-');
    });

    it('usa startDate cuando date es null', () => {
        // Issue #653: date null con startDate presente -> startDate.
        const log = { date: null, startDate: '2026-01-05T12:00:00' } as unknown as LogDates;
        expect(formatLogDate(log)).toBe('05/01/26');
    });

    it('usa startDate cuando date es cadena vacia', () => {
        // Issue #653: date vacio con startDate presente -> startDate (no fecha invalida).
        const log = { date: '', startDate: '2026-01-05T12:00:00' } as unknown as LogDates;
        expect(formatLogDate(log)).toBe('05/01/26');
    });
});
