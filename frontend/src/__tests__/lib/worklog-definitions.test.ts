import { describe, it, expect } from 'vitest';
import {
    getActiveWorklogDefinitions,
    hasActiveWorklogTypes,
    hasActiveHoursWorklogType,
} from '@/lib/worklog-definitions';

// Issue #338: una empresa sin tipos de turno activos no debe ofrecer alta de turnos.
// R-EMP-41: un tipo desactivado deja de salir al crear turnos; los antiguos lo conservan.
// R-TUR-13: el tipo del turno debe existir en worklog_definitions de la empresa.
// Sin fallback a "particular" cuando la empresa no tiene definiciones.

const hours = { label: 'Clase', unit: 'hours', options: [], is_active: true };
const days = { label: 'Viaje', unit: 'days', options: [], is_active: true };
const fixed = { label: 'Jornada fija', unit: 'fixed', options: [], is_active: true };
const inactiveHours = { label: 'Antiguo', unit: 'hours', options: [], is_active: false };

describe('getActiveWorklogDefinitions (#338)', () => {
    // #338: sin definiciones no hay tipos seleccionables (no fallback a "particular")
    it.each([
        ['undefined', undefined],
        ['null', null],
        ['objeto vacio', {}],
    ])('devuelve {} cuando las definiciones son %s', (_label, defs) => {
        expect(getActiveWorklogDefinitions(defs as any)).toEqual({});
    });

    // R-EMP-41: ningun tipo activo
    it('devuelve {} cuando todas las definiciones estan inactivas', () => {
        const defs = { antiguo: inactiveHours, otro: { ...inactiveHours, label: 'Otro' } };
        expect(getActiveWorklogDefinitions(defs as any)).toEqual({});
    });

    // R-EMP-41: unidad en dias, un unico tipo activo
    it('devuelve el tipo cuando solo hay una definicion de unidad days', () => {
        const defs = { viaje: days };
        expect(getActiveWorklogDefinitions(defs as any)).toEqual({ viaje: days });
    });

    // R-EMP-41: unidad fija, un unico tipo activo
    it('devuelve el tipo cuando solo hay una definicion de unidad fixed', () => {
        const defs = { jornada: fixed };
        expect(getActiveWorklogDefinitions(defs as any)).toEqual({ jornada: fixed });
    });

    // R-EMP-41: se conservan solo los activos de una mezcla
    it('filtra las inactivas de una mezcla y conserva las activas', () => {
        const defs = { clase: hours, antiguo: inactiveHours, viaje: days };
        expect(getActiveWorklogDefinitions(defs as any)).toEqual({ clase: hours, viaje: days });
    });

    // R-EMP-41: is_active ausente cuenta como activo (solo is_active === false excluye)
    it('trata una definicion sin is_active como activa', () => {
        const sinFlag = { label: 'Sin flag', unit: 'hours', options: [] };
        const defs = { sinFlag };
        expect(getActiveWorklogDefinitions(defs as any)).toEqual({ sinFlag });
    });

    // Edicion de un turno cuyo tipo ya esta desactivado: el tipo original se conserva
    it('conserva una definicion inactiva si su clave es editingType', () => {
        const defs = { clase: hours, antiguo: inactiveHours };
        expect(getActiveWorklogDefinitions(defs as any, 'antiguo')).toEqual({
            clase: hours,
            antiguo: inactiveHours,
        });
    });

    it('no conserva una inactiva si editingType apunta a otra clave', () => {
        const defs = { clase: hours, antiguo: inactiveHours };
        expect(getActiveWorklogDefinitions(defs as any, 'clase')).toEqual({ clase: hours });
    });
});

describe('hasActiveWorklogTypes (#338)', () => {
    // #338: sin definiciones, no hay tipos activos
    it.each([
        ['undefined', undefined],
        ['null', null],
        ['objeto vacio', {}],
    ])('devuelve false cuando las definiciones son %s', (_label, defs) => {
        expect(hasActiveWorklogTypes(defs as any)).toBe(false);
    });

    // R-EMP-41: todas inactivas equivale a no tener tipos
    it('devuelve false cuando todas las definiciones estan inactivas', () => {
        expect(hasActiveWorklogTypes({ antiguo: inactiveHours } as any)).toBe(false);
    });

    // R-EMP-41: basta un tipo activo, sea cual sea su unidad
    it.each([
        ['hours', { clase: hours }],
        ['days', { viaje: days }],
        ['fixed', { jornada: fixed }],
    ])('devuelve true con una definicion activa de unidad %s', (_unit, defs) => {
        expect(hasActiveWorklogTypes(defs as any)).toBe(true);
    });

    // R-EMP-41: mezcla con al menos un activo
    it('devuelve true con una mezcla que contiene al menos un activo', () => {
        expect(hasActiveWorklogTypes({ antiguo: inactiveHours, clase: hours } as any)).toBe(true);
    });
});

describe('hasActiveHoursWorklogType (#340)', () => {
    it.each([
        ['undefined', undefined],
        ['null', null],
        ['objeto vacio', {}],
    ])('devuelve false cuando las definiciones son %s', (_label, defs) => {
        expect(hasActiveHoursWorklogType(defs as any)).toBe(false);
    });

    it('devuelve true cuando hay un tipo hours activo o sin is_active', () => {
        expect(hasActiveHoursWorklogType({ clase: hours } as any)).toBe(true);
        expect(
            hasActiveHoursWorklogType({
                clase: { label: 'Clase', unit: 'hours', options: [] },
            } as any),
        ).toBe(true);
    });

    it('devuelve false cuando solo hay tipos days activos', () => {
        expect(hasActiveHoursWorklogType({ viaje: days } as any)).toBe(false);
    });

    it('devuelve false cuando solo hay tipos fixed activos', () => {
        expect(hasActiveHoursWorklogType({ jornada: fixed } as any)).toBe(false);
    });

    it('devuelve true en mezcla de hours activo con days y fixed', () => {
        expect(
            hasActiveHoursWorklogType({ clase: hours, viaje: days, jornada: fixed } as any),
        ).toBe(true);
    });

    it('devuelve false cuando el tipo hours esta inactivo y solo days esta activo', () => {
        expect(
            hasActiveHoursWorklogType({ antiguo: inactiveHours, viaje: days } as any),
        ).toBe(false);
    });
});
