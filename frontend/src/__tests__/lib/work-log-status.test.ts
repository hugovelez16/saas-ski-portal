import { describe, it, expect } from 'vitest';
import type { WorkLog, WorkLogSummary } from '@/lib/types';
import {
    getWorkLogStatus,
    getTodayLogs,
    getRecentLogs,
    getManagedStats,
    getSummaryStats,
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

    // Issue #817: la API devuelve startTime/endTime como "HH:mm:ss"; deben interpretarse igual que "HH:mm".
    it('Issue #817: interpreta horas HH:mm:ss para next, live y done', () => {
        const next = makeLog({ startTime: '13:00:00', endTime: '14:00:00' });
        const live = makeLog({ startTime: '09:00:00', endTime: '13:00:00' });
        const done = makeLog({ startTime: '09:00:00', endTime: '11:00:00' });
        expect(getWorkLogStatus(next, NOW)).toBe('next');
        expect(getWorkLogStatus(live, NOW)).toBe('live');
        expect(getWorkLogStatus(done, NOW)).toBe('done');
    });

    // Issue #817: fechas u horas no interpretables no deben dar 'live' sino 'unknown'.
    it('Issue #817: fecha no interpretable devuelve unknown', () => {
        const log = makeLog({ startDate: 'x', endDate: 'x', startTime: '09:00', endTime: '11:00' });
        expect(getWorkLogStatus(log, NOW)).toBe('unknown');
    });

    it('Issue #817: startTime no interpretable devuelve unknown', () => {
        const log = makeLog({ startTime: 'abc', endTime: '11:00' });
        expect(getWorkLogStatus(log, NOW)).toBe('unknown');
    });

    it('Issue #817: endTime no interpretable con startTime pasado devuelve unknown', () => {
        const log = makeLog({ startTime: '09:00', endTime: 'abc' });
        expect(getWorkLogStatus(log, NOW)).toBe('unknown');
    });

    // Issue #817: sin startTime ni endTime, un turno de un dia anterior ya termino.
    it('Issue #817: sin startTime ni endTime, turno de ayer devuelve done', () => {
        const log = makeLog({ startDate: '2026-12-08', endDate: '2026-12-08', startTime: null, endTime: null });
        expect(getWorkLogStatus(log, NOW)).toBe('done');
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

describe('getSummaryStats', () => {
    // Issue #339: el dashboard movil del worker toma los agregados del mes del resumen del servidor
    // (GET /work-logs/summary), no de sumar workLogs en cliente.
    // Mapeo: monthHours=totals.totalHours, monthDays=totals.totalDays, fixedCount=totals.fixedCount,
    // shiftCount=totals.logsCount, monthNet=totals.totalNet, monthGross=totals.totalGross,
    // activeDays=totals.uniqueDays.

    // Resumen completo: 4 turnos, 7 horas, 3 dias distintos, 2 turnos fijos, neto 110 y bruto 130.
    const fullSummary: WorkLogSummary = {
        startDate: '2026-12-01',
        endDate: '2026-12-31',
        totals: {
            logsCount: 4,
            totalHours: 7,
            totalDays: 3,
            fixedCount: 2,
            totalNet: 110,
            totalGross: 130,
            uniqueDays: 3,
            activeUsers: 1,
        },
        byType: [
            { type: 'particular', unit: 'hours', logsCount: 3, hours: 7, net: 100, gross: 120 },
            { type: 'fijo', unit: 'fixed', logsCount: 1, hours: 0, net: 10, gross: 10 },
        ],
        byDay: [],
        byUser: [],
    };

    it('devuelve las metricas del mes a partir de totals del resumen', () => {
        // Issue #339: cada campo sale de su equivalente en totals
        expect(getSummaryStats(fullSummary)).toEqual({
            monthHours: 7,
            monthDays: 3,
            fixedCount: 2,
            shiftCount: 4,
            monthNet: 110,
            monthGross: 130,
            activeDays: 3,
        });
    });

    it('con summary undefined devuelve todas las metricas a 0', () => {
        // Issue #339: sin resumen (carga pendiente o error) no hay cifras que mostrar
        expect(getSummaryStats(undefined)).toEqual({
            monthHours: 0,
            monthDays: 0,
            fixedCount: 0,
            shiftCount: 0,
            monthNet: 0,
            monthGross: 0,
            activeDays: 0,
        });
    });

    it('no suma horas, dias ni fijos entre si: cada metrica sale de su propio campo', () => {
        // Issue #339: horas, dias trabajados y turnos fijos tienen unidades distintas y no se mezclan
        const mixed: WorkLogSummary = {
            ...fullSummary,
            totals: {
                ...fullSummary.totals,
                logsCount: 5,
                totalHours: 5,
                totalDays: 2,
                fixedCount: 3,
                uniqueDays: 4,
            },
        };
        const stats = getSummaryStats(mixed);
        expect(stats.monthHours).toBe(5);
        expect(stats.monthDays).toBe(2);
        expect(stats.fixedCount).toBe(3);
        expect(stats.shiftCount).toBe(5);
        expect(stats.activeDays).toBe(4);
    });

    it('no recalcula desde byType: solo usa totals', () => {
        // Issue #339: el resultado sale de totals aunque byType traiga otros valores
        const inconsistentByType: WorkLogSummary = {
            ...fullSummary,
            byType: [{ type: 'particular', unit: 'hours', logsCount: 99, hours: 999, net: 999, gross: 999 }],
        };
        const stats = getSummaryStats(inconsistentByType);
        expect(stats.monthHours).toBe(7);
        expect(stats.shiftCount).toBe(4);
        expect(stats.monthNet).toBe(110);
    });
});
