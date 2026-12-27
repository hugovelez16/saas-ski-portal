import { describe, it, expect } from 'vitest';
import { defaultPlusQuantity } from '@/lib/worklog-definitions';

// Issue #548: cantidad por defecto de un plus por unidad, segun la unidad del tipo de turno.
// unit "days": dias naturales entre startDate y endDate (ambos incluidos). Sin ambas fechas: 1.
// unit "hours": horas entre startTime y endTime, +24 si fin < inicio, 2 decimales. Sin horas: 1.
// Cualquier otra unidad ("fixed"): 1.

describe('defaultPlusQuantity unit days (#548)', () => {
    // #548: rango de tres dias naturales, ambos extremos incluidos.
    it('cuenta dias naturales incluyendo inicio y fin', () => {
        expect(defaultPlusQuantity('days', { startDate: '2026-01-10', endDate: '2026-01-12' })).toBe(3);
    });

    // #548: mismo dia de inicio y fin cuenta como 1.
    it('mismo dia de inicio y fin vale 1', () => {
        expect(defaultPlusQuantity('days', { startDate: '2026-01-10', endDate: '2026-01-10' })).toBe(1);
    });

    // #548: cruce de mes (dias naturales, no diferencia de meses).
    it('cuenta bien un rango que cruza de mes', () => {
        expect(defaultPlusQuantity('days', { startDate: '2026-01-30', endDate: '2026-02-01' })).toBe(3);
    });

    // #548: año bisiesto, 28 feb -> 1 mar de 2028 son 3 dias.
    it('cuenta bien un rango que cruza febrero bisiesto', () => {
        expect(defaultPlusQuantity('days', { startDate: '2028-02-28', endDate: '2028-03-01' })).toBe(3);
    });

    // #548: sin fecha de fin no hay rango: 1.
    it('sin endDate devuelve 1', () => {
        expect(defaultPlusQuantity('days', { startDate: '2026-01-10' })).toBe(1);
    });

    // #548: sin fecha de inicio no hay rango: 1.
    it('sin startDate devuelve 1', () => {
        expect(defaultPlusQuantity('days', { endDate: '2026-01-12' })).toBe(1);
    });
});

describe('defaultPlusQuantity unit hours (#548)', () => {
    // #548: 09:00 a 11:30 son 2,5 horas.
    it('calcula horas con fracciones', () => {
        expect(defaultPlusQuantity('hours', { startTime: '09:00', endTime: '11:30' })).toBe(2.5);
    });

    // #548: fin anterior al inicio cuenta como turno que cruza medianoche (+24 h).
    it('suma 24 horas cuando el fin es anterior al inicio', () => {
        expect(defaultPlusQuantity('hours', { startTime: '22:00', endTime: '02:00' })).toBe(4);
    });

    // #548: el resultado se redondea a 2 decimales (20 min = 0,3333 h -> 0,33).
    it('redondea a 2 decimales', () => {
        expect(defaultPlusQuantity('hours', { startTime: '09:00', endTime: '09:20' })).toBe(0.33);
    });

    // #548: sin horas no hay duracion: 1.
    it('sin horas devuelve 1', () => {
        expect(defaultPlusQuantity('hours', {})).toBe(1);
    });

    // #548: falta una de las dos horas: 1.
    it('con solo hora de inicio devuelve 1', () => {
        expect(defaultPlusQuantity('hours', { startTime: '09:00' })).toBe(1);
    });
});

describe('defaultPlusQuantity otras unidades (#548)', () => {
    // #548: unidad fixed siempre vale 1, aunque haya fechas y horas.
    it('unit fixed devuelve 1 aunque haya fechas y horas', () => {
        expect(
            defaultPlusQuantity('fixed', {
                startDate: '2026-01-10',
                endDate: '2026-01-12',
                startTime: '09:00',
                endTime: '11:00',
            }),
        ).toBe(1);
    });

    // #548: cualquier otra unidad desconocida vale 1.
    it('unidad desconocida devuelve 1', () => {
        expect(defaultPlusQuantity('weeks', { startDate: '2026-01-10', endDate: '2026-01-12' })).toBe(1);
    });
});
