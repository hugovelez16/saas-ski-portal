import { describe, it, expect } from 'vitest';
import {
    dayKey,
    logsForDay,
    buildMonthGrid,
    buildWeek,
    timelineRange,
    layoutTimeline,
} from '@/components/work-log-calendar-beta/utils';
import { makeLog } from './fixtures';

// Spec #822, seccion 1: utilidades puras del calendario beta.
const day = (y: number, m: number, d: number) => new Date(y, m - 1, d, 12);

describe('dayKey', () => {
    it('devuelve yyyy-MM-dd en hora local', () => {
        expect(dayKey(new Date(2027, 0, 5, 0, 30))).toBe('2027-01-05');
    });
});

describe('logsForDay', () => {
    // Spec #822, seccion 1: incluye turnos que cubren el dia; ordena por startTime con null como 00:00.
    it('incluye turnos multidia que cubren el dia y ordena por hora', () => {
        const multidia = makeLog({ startDate: '2027-01-04', endDate: '2027-01-06', startTime: null, endTime: null });
        const tarde = makeLog({ startTime: '15:00:00', endTime: '17:00:00' });
        const manana = makeLog({ startTime: '08:00:00', endTime: '10:00:00' });
        const otroDia = makeLog({ startDate: '2027-01-07', endDate: '2027-01-07' });

        const res = logsForDay([tarde, otroDia, manana, multidia], day(2027, 1, 6));

        expect(res.map((l) => l.id)).toEqual([multidia.id, manana.id, tarde.id]);
    });

    // Spec #822, seccion 1: sin endDate el turno termina el dia de inicio.
    it('trata un turno sin endDate como de un solo dia', () => {
        const log = makeLog({ startDate: '2027-01-06', endDate: '' });

        expect(logsForDay([log], day(2027, 1, 6))).toHaveLength(1);
        expect(logsForDay([log], day(2027, 1, 7))).toHaveLength(0);
    });
});

describe('buildMonthGrid', () => {
    // Spec #822, seccion 1: semanas completas lunes-domingo que cubren el mes.
    it('empieza en lunes y termina en domingo cubriendo el mes', () => {
        const grid = buildMonthGrid(day(2027, 1, 15));

        expect(dayKey(grid[0])).toBe('2026-12-28');
        expect(grid).toHaveLength(35);
        expect(dayKey(grid[34])).toBe('2027-01-31');
    });
});

describe('buildWeek', () => {
    // Spec #822, seccion 1: 7 dias de lunes a domingo.
    it('devuelve la semana completa de lunes a domingo', () => {
        const week = buildWeek(day(2027, 1, 6));

        expect(week.map(dayKey)).toEqual([
            '2027-01-04', '2027-01-05', '2027-01-06', '2027-01-07',
            '2027-01-08', '2027-01-09', '2027-01-10',
        ]);
    });
});

describe('timelineRange', () => {
    // Spec #822, seccion 1: horas enteras; parte de la preferencia y se amplia con los turnos.
    it('amplia la preferencia para incluir turnos fuera de ella', () => {
        const logs = [makeLog({ startTime: '05:30:00', endTime: '23:15:00' })];

        expect(timelineRange(logs, { start: 6, end: 22 })).toEqual({ start: 5, end: 24 });
    });

    it('sin turnos con hora devuelve la preferencia', () => {
        expect(timelineRange([makeLog({ startTime: null })], { start: 6, end: 22 })).toEqual({ start: 6, end: 22 });
    });
});

describe('layoutTimeline', () => {
    // Spec #822, seccion 1: solo turnos con hora; sin fin valido dura 60 min.
    it('ignora turnos sin hora y da 60 minutos a los que no tienen fin valido', () => {
        const sinHora = makeLog({ startTime: null });
        const sinFin = makeLog({ startTime: '13:00:00', endTime: null });
        const finAnterior = makeLog({ startTime: '14:00:00', endTime: '13:00:00' });

        const res = layoutTimeline([sinHora, sinFin, finAnterior]);

        expect(res.map((r) => r.log.id)).toEqual([sinFin.id, finAnterior.id]);
        expect(res[0]).toMatchObject({ startMin: 13 * 60, endMin: 14 * 60 });
        expect(res[1]).toMatchObject({ startMin: 14 * 60, endMin: 15 * 60 });
    });

    // Spec #822, seccion 1: los turnos solapados reparten carriles.
    it('reparte carriles a los turnos solapados', () => {
        const a = makeLog({ startTime: '09:00:00', endTime: '11:00:00' });
        const b = makeLog({ startTime: '10:00:00', endTime: '12:00:00' });
        const c = makeLog({ startTime: '13:00:00', endTime: '14:00:00' });

        const res = layoutTimeline([a, b, c]);
        const fila = (id: string) => res.find((r) => r.log.id === id)!;

        expect(fila(a.id).lane).not.toBe(fila(b.id).lane);
        expect(fila(a.id).lanes).toBe(2);
        expect(fila(b.id).lanes).toBe(2);
        expect(fila(c.id).lanes).toBe(1);
    });
});
