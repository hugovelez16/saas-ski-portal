import { describe, it, expect } from 'vitest';
import { getRoleLabel } from '@/lib/roles';

// Issue #491: los textos visibles de las pantallas basicas van en espanol.
// El rol se muestra con su etiqueta; la clave interna nunca llega a la pantalla.

describe('getRoleLabel (#491)', () => {
    it.each([
        ['worker', 'Trabajador'],
        ['manager', 'Gestor'],
        ['admin', 'Administrador'],
        ['company_admin', 'Administrador'],
    ])('el rol "%s" se muestra como "%s"', (role, expected) => {
        expect(getRoleLabel(role)).toBe(expected);
    });

    it.each([
        ['ADMIN', 'Administrador'],
        ['Manager', 'Gestor'],
        ['WORKER', 'Trabajador'],
        ['Company_Admin', 'Administrador'],
    ])('es indiferente a mayusculas y minusculas: "%s" -> "%s"', (role, expected) => {
        expect(getRoleLabel(role)).toBe(expected);
    });
});
