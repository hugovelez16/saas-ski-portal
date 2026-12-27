import { describe, it, expect, beforeEach } from 'vitest';
import { getNavDirection, registerTabOrder, setNavDirection } from './nav-direction';

// Issue #645: direccion de navegacion para las transiciones de ruta en movil.
// registerTabOrder guarda estado de modulo: se limpia antes de cada test.

describe('getNavDirection (#645)', () => {
    beforeEach(() => {
        registerTabOrder([]);
    });

    // Ruta mas profunda que la actual: avance.
    it('ruta mas profunda devuelve forward', () => {
        expect(getNavDirection('/list', '/list/42')).toBe('forward');
    });

    // Ruta menos profunda que la actual: retroceso.
    it('ruta menos profunda devuelve back', () => {
        expect(getNavDirection('/list/42', '/list')).toBe('back');
    });

    // Misma profundidad: el orden de las pestañas de la barra inferior decide.
    it('misma profundidad hacia una pestana de mayor indice devuelve forward', () => {
        registerTabOrder(['/dashboard', '/list', '/calendar']);
        expect(getNavDirection('/dashboard', '/list')).toBe('forward');
        expect(getNavDirection('/list', '/calendar')).toBe('forward');
    });

    it('misma profundidad hacia una pestana de menor indice devuelve back', () => {
        registerTabOrder(['/dashboard', '/list', '/calendar']);
        expect(getNavDirection('/list', '/dashboard')).toBe('back');
        expect(getNavDirection('/calendar', '/list')).toBe('back');
    });

    // Sin orden registrado no hay forma de saber la direccion: se asume avance.
    it('sin orden de pestanas devuelve forward en la misma profundidad', () => {
        expect(getNavDirection('/dashboard', '/list')).toBe('forward');
        expect(getNavDirection('/list', '/dashboard')).toBe('forward');
    });

    it('ignora query y hash al calcular la profundidad', () => {
        expect(getNavDirection('/list?page=2', '/list/42#detalle')).toBe('forward');
        expect(getNavDirection('/list/42?tab=a', '/list#top')).toBe('back');
    });

    it('misma ruta con distinta query devuelve forward por defecto', () => {
        registerTabOrder(['/list']);
        expect(getNavDirection('/list?a=1', '/list?b=2')).toBe('forward');
    });
});

describe('setNavDirection (#645)', () => {
    beforeEach(() => {
        delete document.documentElement.dataset.navDirection;
    });

    // La direccion se publica en <html data-nav-direction> para que el CSS elija la animacion.
    it('escribe back en document.documentElement.dataset.navDirection', () => {
        setNavDirection('back');
        expect(document.documentElement.dataset.navDirection).toBe('back');
    });

    it('sobrescribe el valor anterior con forward', () => {
        setNavDirection('back');
        setNavDirection('forward');
        expect(document.documentElement.dataset.navDirection).toBe('forward');
    });
});
