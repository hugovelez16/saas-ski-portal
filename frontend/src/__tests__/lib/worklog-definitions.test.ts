import { describe, it, expect } from 'vitest';
import {
    getActiveWorklogDefinitions,
    getWorklogTypeLabel,
    hasActiveWorklogTypes,
    hasActiveHoursWorklogType,
    normalizeWorklogOptions,
    perUnitLabel,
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

// R-TAR-17: un plus es una option con modo de calculo per_unit (fijo o por unidad).
describe('normalizeWorklogOptions (R-TAR-17)', () => {
    // R-TAR-17: valores que no son una lista no producen pluses
    it.each([
        ['undefined', undefined],
        ['null', null],
        ['cadena sola', 'festivo'],
        ['objeto', { name: 'festivo', per_unit: true }],
    ])('devuelve [] cuando options es %s', (_label, options) => {
        expect(normalizeWorklogOptions(options)).toEqual([]);
    });

    // R-TAR-17: una cadena (formato retirado) se ignora; no produce plus
    it('ignora una cadena y no la convierte en plus', () => {
        expect(normalizeWorklogOptions(['festivo'])).toEqual([]);
    });

    // R-TAR-17: un objeto conserva per_unit solo si es true
    it('conserva per_unit true y normaliza el resto a false', () => {
        expect(
            normalizeWorklogOptions([
                { name: 'nocturno', per_unit: true },
                { name: 'festivo', per_unit: false },
                { name: 'sin_flag' },
                { name: 'texto', per_unit: 'true' },
            ]),
        ).toEqual([
            { name: 'nocturno', per_unit: true },
            { name: 'festivo', per_unit: false },
            { name: 'sin_flag', per_unit: false },
            { name: 'texto', per_unit: false },
        ]);
    });

    // R-TAR-17: se ignoran las entradas sin nombre valido
    it('ignora entradas sin name cadena no vacia', () => {
        expect(
            normalizeWorklogOptions([
                { per_unit: true },
                { name: '', per_unit: true },
                { name: 42, per_unit: true },
                null,
                7,
                'valida',
                { name: 'valida' },
            ]),
        ).toEqual([{ name: 'valida', per_unit: false }]);
    });

    // R-TAR-17: las cadenas se ignoran mezcladas con objetos; los objetos conservan su orden
    it('ignora las cadenas y mantiene el orden de los objetos', () => {
        expect(
            normalizeWorklogOptions(['a', { name: 'b', per_unit: true }, 'c', { name: 'd', per_unit: false }]),
        ).toEqual([
            { name: 'b', per_unit: true },
            { name: 'd', per_unit: false },
        ]);
    });
});

// R-TAR-17: el texto del modo de calculo que se muestra en la pantalla del miembro.
describe('perUnitLabel (R-TAR-17)', () => {
    // R-TAR-17: un plus fijo por turno no depende de la unidad del tipo
    it.each([
        ['hours', 'Fijo por turno'],
        ['days', 'Fijo por turno'],
        ['fixed', 'Fijo por turno'],
        [undefined, 'Fijo por turno'],
    ])('con unidad %s y per_unit false devuelve "Fijo por turno"', (unit, expected) => {
        expect(perUnitLabel(unit, false)).toBe(expected);
    });

    // R-TAR-17: por unidad en tipo de horas
    it('con per_unit true y unidad hours devuelve "Por hora"', () => {
        expect(perUnitLabel('hours', true)).toBe('Por hora');
    });

    // R-TAR-17: por unidad en tipo de dias
    it('con per_unit true y unidad days devuelve "Por día"', () => {
        expect(perUnitLabel('days', true)).toBe('Por día');
    });

    // R-TAR-17: por unidad en tipo fijo o sin unidad conocida
    it.each([
        ['fixed', 'Por unidad'],
        ['otra', 'Por unidad'],
        [undefined, 'Por unidad'],
    ])('con per_unit true y unidad %s devuelve "Por unidad"', (unit, expected) => {
        expect(perUnitLabel(unit, true)).toBe(expected);
    });
});

// Issue #491: /list muestra el tipo de turno con su label; sin label, la clave humanizada.
describe('getWorklogTypeLabel (#491)', () => {
    it('devuelve el label de la definicion de la empresa', () => {
        expect(getWorklogTypeLabel({ clases_surf: { label: 'Clases de surf' } }, 'clases_surf')).toBe('Clases de surf');
    });

    it('sin label, humaniza la clave: "clases_surf" -> "Clases surf"', () => {
        expect(getWorklogTypeLabel({ clases_surf: { unit: 'hours' } }, 'clases_surf')).toBe('Clases surf');
    });

    it('con label vacio o solo espacios, humaniza la clave', () => {
        expect(getWorklogTypeLabel({ clases_surf: { label: '   ' } }, 'clases_surf')).toBe('Clases surf');
        expect(getWorklogTypeLabel({ clases_surf: { label: '' } }, 'clases_surf')).toBe('Clases surf');
    });

    it('si la clave no tiene definicion en la empresa, humaniza la clave', () => {
        expect(getWorklogTypeLabel({}, 'clases_surf')).toBe('Clases surf');
        expect(getWorklogTypeLabel(null, 'clases_surf')).toBe('Clases surf');
    });

    it('clave vacia o undefined devuelve cadena vacia', () => {
        expect(getWorklogTypeLabel({ clases_surf: { label: 'Clases de surf' } }, '')).toBe('');
        expect(getWorklogTypeLabel({ clases_surf: { label: 'Clases de surf' } }, undefined)).toBe('');
    });
});
