import { describe, it, expect } from 'vitest';
import type { WorkLog } from '@/lib/types';
import {
    getWorkLogStatus,
    getTodayLogs,
    getRecentLogs,
    getManagedStats,
    getAutonomousStats,
} from '@/lib/work-log-status';

// Issue #302: logica pura de estado y agregados de turnos para el dashboard movil del worker.
// Fechas fijas en hora local para que el test sea determinista.

const NOW = new Date(2026, 11, 9, 12, 0); // miercoles 9 dic 2026, 12:00 local
const SELECTED = new Date(2026, 11, 9);

const makeLog = (over: Partial<WorkLog> = {}): WorkLog =>
    ({
        id: crypto.randomUUID(),
        userId: 'u-1',
        companyId: 'c-1',
        type: 'particular',
        startDate: '2026-12-09',
        endDate: '2026-12-09',
        startTime: '09:00',
        endTime: '11:00',
        netAmount: 0,
        grossAmount: 0,
        extraData: { datos: {}, opciones: {} },
        description: null,
        createdAt: '',
        updatedAt: '',
        ...over,
    }) as WorkLog;

describe('getWorkLogStatus', () => {
    // Regla: inicio = startDate + startTime; fin = endDate + endTime (hora local).
    it('devuelve next si now es anterior al inicio', () => {
        const log = makeLog({ startTime: '13:00', endTime: '14:00' });
        expect(getWorkLogStatus(log, NOW)).toBe('next');
    });

    it('devuelve live si now esta dentro del intervalo', () => {
        const log = makeLog({ startTime: '09:00', endTime: '13:00' });
        expect(getWorkLogStatus(log, NOW)).toBe('live');
    });

    it('devuelve done si now es posterior al fin', () => {
        const log = makeLog({ startTime: '09:00', endTime: '11:00' });
        expect(getWorkLogStatus(log, NOW)).toBe('done');
    });

    it('trata el instante exacto de inicio como live (now < inicio es next)', () => {
        const log = makeLog({ startTime: '12:00', endTime: '13:00' });
        expect(getWorkLogStatus(log, NOW)).toBe('live');
    });

    it('trata el instante exacto de fin como live (now > fin es done)', () => {
        const log = makeLog({ startTime: '09:00', endTime: '12:00' });
        expect(getWorkLogStatus(log, NOW)).toBe('live');
    });

    it('sin startTime el inicio es 00:00 del startDate', () => {
        const log = makeLog({ startTime: null, endTime: '23:00' });
        expect(getWorkLogStatus(log, new Date(2026, 11, 9, 0, 0))).toBe('live');
        expect(getWorkLogStatus(log, new Date(2026, 11, 8, 23, 59))).toBe('next');
    });

    it('sin endTime el fin es 23:59:59 del endDate', () => {
        const log = makeLog({ startTime: '09:00', endTime: null });
        expect(getWorkLogStatus(log, new Date(2026, 11, 9, 23, 59, 0))).toBe('live');
        expect(getWorkLogStatus(log, new Date(2026, 11, 10, 0, 0, 0))).toBe('done');
    });

    it('respeta turnos que cruzan medianoche', () => {
        const log = makeLog({ startDate: '2026-12-08', endDate: '2026-12-09', startTime: '22:00', endTime: '02:00' });
        expect(getWorkLogStatus(log, new Date(2026, 11, 9, 1, 0))).toBe('live');
        expect(getWorkLogStatus(log, new Date(2026, 11, 9, 3, 0))).toBe('done');
    });
});

describe('getTodayLogs', () => {
    // Regla: turnos cuyo startDate es la fecha local de now, ordenados por startTime asc.
    it('filtra por la fecha local de now y ordena por startTime', () => {
        const late = makeLog({ startDate: '2026-12-09', startTime: '16:00', endTime: '18:00' });
        const early = makeLog({ startDate: '2026-12-09', startTime: '09:00', endTime: '11:00' });
        const yesterday = makeLog({ startDate: '2026-12-08', startTime: '10:00', endTime: '12:00' });
        const result = getTodayLogs([late, yesterday, early], NOW);
        expect(result.map((l) => l.id)).toEqual([early.id, late.id]);
    });

    it('devuelve lista vacia si no hay turnos hoy', () => {
        expect(getTodayLogs([makeLog({ startDate: '2026-12-01' })], NOW)).toEqual([]);
    });
});

describe('getRecentLogs', () => {
    // Regla: orden descendente por startDate+startTime, recortado a limit (por defecto 5).
    const logs = [
        makeLog({ startDate: '2026-12-01', startTime: '09:00' }),
        makeLog({ startDate: '2026-12-03', startTime: '09:00' }),
        makeLog({ startDate: '2026-12-02', startTime: '17:00' }),
        makeLog({ startDate: '2026-12-05', startTime: '08:00' }),
        makeLog({ startDate: '2026-12-04', startTime: '10:00' }),
        makeLog({ startDate: '2026-12-06', startTime: '10:00' }),
        makeLog({ startDate: '2026-12-07', startTime: '10:00' }),
    ];

    it('ordena de mas reciente a mas antiguo y recorta a 5 por defecto', () => {
        const result = getRecentLogs(logs);
        expect(result).toHaveLength(5);
        expect(result.map((l) => `${l.startDate} ${l.startTime}`)).toEqual([
            '2026-12-07 10:00',
            '2026-12-06 10:00',
            '2026-12-05 08:00',
            '2026-12-04 10:00',
            '2026-12-03 09:00',
        ]);
    });

    it('respeta el limite pasado por parametro', () => {
        expect(getRecentLogs(logs, 2).map((l) => l.startDate)).toEqual(['2026-12-07', '2026-12-06']);
    });
});

describe('getManagedStats', () => {
    // Regla: weekHours = horas de la semana lunes-domingo de now; monthCount = turnos del mes de selectedDate.
    const logs = [
        makeLog({ startDate: '2026-12-07', durationHours: 2 }), // lunes de la semana de now
        makeLog({ startDate: '2026-12-13', duration: 3, durationHours: undefined }), // domingo de la semana de now
        makeLog({ startDate: '2026-12-06', durationHours: 5 }), // domingo anterior, fuera de semana
        makeLog({ startDate: '2026-12-14', durationHours: 5 }), // lunes siguiente, fuera de semana
        makeLog({ startDate: '2026-12-01', durationHours: 1 }), // mismo mes, otra semana
        makeLog({ startDate: '2026-11-20', durationHours: 4 }), // otro mes
    ];

    it('suma solo las horas de la semana de now (lunes a domingo)', () => {
        // 2 (lunes 7) + 3 (domingo 13) = 5
        expect(getManagedStats(logs, NOW, SELECTED).weekHours).toBe(5);
    });

    it('cuenta los turnos del mes de selectedDate', () => {
        // Diciembre 2026: 12-07, 12-13, 12-06, 12-14, 12-01 = 5
        expect(getManagedStats(logs, NOW, SELECTED).monthCount).toBe(5);
    });

    it('cuenta el mes de selectedDate y no el de now', () => {
        // Noviembre 2026: solo 11-20
        expect(getManagedStats(logs, NOW, new Date(2026, 10, 15)).monthCount).toBe(1);
    });

    it('usa duration cuando durationHours no esta definido y 0 si no hay ninguno', () => {
        const extra = [makeLog({ startDate: '2026-12-08', durationHours: undefined, duration: undefined })];
        expect(getManagedStats(extra, NOW, SELECTED)).toEqual({ weekHours: 0, monthCount: 1 });
    });
});

describe('getAutonomousStats', () => {
    // Issue #317, identidad visual: agregados del mes de selectedDate, sin estados de cobro.
    // Importe de un turno = Number(netAmount ?? grossAmount ?? amount) || 0.
    // monthAmount = suma de importes de TODOS los turnos del mes (sin distinguir estado).
    // activeDays = dias distintos (startDate.slice(0,10)) con al menos un turno en el mes.
    const logs = [
        // done (fin 2026-12-07 11:00), netAmount 40
        makeLog({ startDate: '2026-12-07', startTime: '09:00', endTime: '11:00', durationHours: 2, netAmount: 40 }),
        // done, sin netAmount: usa grossAmount 30
        makeLog({ startDate: '2026-12-08', startTime: '09:00', endTime: '10:00', durationHours: 1, netAmount: undefined as unknown as number, grossAmount: 30 }),
        // live (9 dic 10:00-13:00), netAmount 25
        makeLog({ startDate: '2026-12-09', startTime: '10:00', endTime: '13:00', durationHours: 3, netAmount: 25 }),
        // next (9 dic 13:00-14:00), sin netAmount ni grossAmount: usa amount 15
        makeLog({
            startDate: '2026-12-09',
            startTime: '13:00',
            endTime: '14:00',
            durationHours: 1,
            netAmount: undefined as unknown as number,
            grossAmount: undefined as unknown as number,
            amount: 15,
        }),
        // fuera del mes seleccionado (noviembre): no cuenta en nada
        makeLog({ startDate: '2026-11-25', startTime: '09:00', endTime: '11:00', durationHours: 2, netAmount: 99 }),
    ];

    it('suma horas y cuenta turnos del mes de selectedDate', () => {
        const stats = getAutonomousStats(logs, NOW, SELECTED);
        expect(stats.monthHours).toBe(7); // 2 + 1 + 3 + 1
        expect(stats.shiftCount).toBe(4);
    });

    it('monthAmount suma el importe neto de todos los turnos del mes sin distinguir estado', () => {
        // Issue #317: 40 (done, netAmount) + 30 (done, grossAmount) + 25 (live) + 15 (next, amount); noviembre queda fuera
        expect(getAutonomousStats(logs, NOW, SELECTED).monthAmount).toBe(110);
    });

    it('activeDays cuenta los dias distintos con turnos del mes', () => {
        // Issue #317: 7, 8 y 9 de diciembre (el 9 tiene dos turnos); noviembre queda fuera
        expect(getAutonomousStats(logs, NOW, SELECTED).activeDays).toBe(3);
    });

    it('activeDays cuenta un dia una sola vez aunque tenga dos turnos, y excluye los de otro mes', () => {
        // Issue #317: dos turnos el 7 dic cuentan 1 dia; el turno de noviembre no cuenta
        const sameDay = [
            makeLog({ startDate: '2026-12-07', startTime: '09:00', endTime: '10:00', netAmount: 20 }),
            makeLog({ startDate: '2026-12-07', startTime: '11:00', endTime: '12:00', netAmount: 15 }),
            makeLog({ startDate: '2026-11-30', startTime: '09:00', endTime: '10:00', netAmount: 99 }),
        ];
        const stats = getAutonomousStats(sameDay, NOW, SELECTED);
        expect(stats.activeDays).toBe(1);
        expect(stats.shiftCount).toBe(2);
        expect(stats.monthAmount).toBe(35);
    });

    it('usa netAmount aunque sea 0 (?? no ||) y convierte importes no numericos a 0', () => {
        const edge = [
            makeLog({ startDate: '2026-12-07', startTime: '09:00', endTime: '10:00', netAmount: 0, grossAmount: 50 }),
            makeLog({ startDate: '2026-12-07', startTime: '11:00', endTime: '12:00', netAmount: NaN, grossAmount: 20 }),
        ];
        // netAmount 0 es un valor definido: el importe es 0, no 50. NaN -> 0 (|| 0).
        expect(getAutonomousStats(edge, NOW, SELECTED).monthAmount).toBe(0);
    });

    it('devuelve ceros si no hay turnos en el mes', () => {
        expect(getAutonomousStats([], NOW, SELECTED)).toEqual({
            monthHours: 0,
            shiftCount: 0,
            monthAmount: 0,
            activeDays: 0,
        });
    });
});
