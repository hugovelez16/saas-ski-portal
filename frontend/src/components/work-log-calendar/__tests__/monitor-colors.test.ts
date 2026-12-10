// Issue #247: color estable por monitor.
import { describe, it, expect } from 'vitest';
import { colorForMember } from '../monitor-colors';

describe('colorForMember', () => {
    it('asigna colores por posicion en la lista ordenada', () => {
        const ids = ['u-a', 'u-b', 'u-c'];
        expect(colorForMember('u-a', ids)).toBe('sky');
        expect(colorForMember('u-b', ids)).toBe('emerald');
        expect(colorForMember('u-c', ids)).toBe('rose');
    });

    it('cicla por los 6 colores a partir del septimo miembro', () => {
        const ids = Array.from({ length: 7 }, (_, i) => `u-${i}`);
        expect(colorForMember('u-5', ids)).toBe('orange');
        expect(colorForMember('u-6', ids)).toBe('sky');
    });

    it('es estable: la misma lista da el mismo color', () => {
        const ids = ['u-x', 'u-y'];
        expect(colorForMember('u-y', ids)).toBe(colorForMember('u-y', [...ids]));
    });

    it('devuelve el primer color si el usuario no esta en la lista', () => {
        expect(colorForMember('desconocido', ['u-a'])).toBe('sky');
    });
});
