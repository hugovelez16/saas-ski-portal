// Issue #247: visibilidad de importes y del detalle de turnos en el calendario.
// R-ACC-62, R-TUR-32: solo manager y platform_admin ven importes; el worker solo abre su propio turno.
import { describe, it, expect } from 'vitest';
import {
    canSeeAmounts,
    canOpenLogDetail,
    stripAmounts,
    type CalendarViewer,
} from '../work-log-visibility';

const viewer = (role: CalendarViewer['role'], userId = 'user-self'): CalendarViewer => ({
    userId,
    role,
});

describe('canSeeAmounts', () => {
    // R-ACC-62, R-TUR-32
    it('permite ver importes a manager', () => {
        expect(canSeeAmounts(viewer('manager'))).toBe(true);
    });

    it('permite ver importes a platform_admin', () => {
        expect(canSeeAmounts(viewer('platform_admin'))).toBe(true);
    });

    it('niega importes a worker', () => {
        // R-TUR-32: el worker no ve importes
        expect(canSeeAmounts(viewer('worker'))).toBe(false);
    });

    it('niega importes sin rol', () => {
        expect(canSeeAmounts(viewer(null))).toBe(false);
    });
});

describe('canOpenLogDetail', () => {
    // R-TUR-32: el worker solo abre el detalle de sus propios turnos
    it('worker abre su propio turno', () => {
        expect(canOpenLogDetail(viewer('worker', 'user-1'), { userId: 'user-1' })).toBe(true);
    });

    it('worker no abre el turno de otro usuario', () => {
        // R-TUR-32
        expect(canOpenLogDetail(viewer('worker', 'user-1'), { userId: 'user-2' })).toBe(false);
    });

    it('manager abre cualquier turno', () => {
        expect(canOpenLogDetail(viewer('manager', 'mgr-1'), { userId: 'user-2' })).toBe(true);
    });

    it('manager abre su propio turno', () => {
        expect(canOpenLogDetail(viewer('manager', 'mgr-1'), { userId: 'mgr-1' })).toBe(true);
    });

    it('platform_admin abre cualquier turno', () => {
        expect(canOpenLogDetail(viewer('platform_admin', 'pa-1'), { userId: 'user-2' })).toBe(true);
    });

    it('sin rol no abre ningun turno', () => {
        // Sin rol, ni siquiera el turno propio
        expect(canOpenLogDetail(viewer(null, 'user-1'), { userId: 'user-1' })).toBe(false);
        expect(canOpenLogDetail(viewer(null, 'user-1'), { userId: 'user-2' })).toBe(false);
    });
});

describe('stripAmounts', () => {
    // Quitar importes antes de mostrar datos a roles sin permiso (R-ACC-62, R-TUR-32)
    const original = () => ({
        id: 'log-1',
        userId: 'user-1',
        type: 'Turno',
        description: 'Clase',
        netAmount: 100.5,
        grossAmount: 121.6,
    });

    it('elimina netAmount y grossAmount', () => {
        const stripped = stripAmounts(original());
        expect('netAmount' in stripped).toBe(false);
        expect('grossAmount' in stripped).toBe(false);
    });

    it('conserva el resto de claves con sus valores', () => {
        const stripped = stripAmounts(original());
        expect(stripped).toEqual({
            id: 'log-1',
            userId: 'user-1',
            type: 'Turno',
            description: 'Clase',
        });
    });

    it('no muta el objeto original', () => {
        const log = original();
        const snapshot = JSON.parse(JSON.stringify(log));
        const stripped = stripAmounts(log);
        expect(log).toEqual(snapshot);
        expect(log).toHaveProperty('netAmount', 100.5);
        expect(log).toHaveProperty('grossAmount', 121.6);
        expect(stripped).not.toBe(log);
    });

    it('funciona si el log no trae importes', () => {
        const stripped = stripAmounts({ id: 'log-2', userId: 'user-2' });
        expect(stripped).toEqual({ id: 'log-2', userId: 'user-2' });
    });
});
