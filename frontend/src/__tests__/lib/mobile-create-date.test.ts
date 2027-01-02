import { describe, it, expect, afterEach } from 'vitest';
import { setMobileCreateDate, getMobileCreateDate } from '@/lib/mobile-create-date';

// Spec #822, seccion 4: fecha publicada por el calendario beta para el "+" de la barra movil.

afterEach(() => {
    setMobileCreateDate(null);
});

describe('mobile-create-date', () => {
    it('sin fecha publicada devuelve null', () => {
        expect(getMobileCreateDate()).toBeNull();
    });

    // Spec #822, seccion 4: get devuelve una copia a mediodia local (el dialogo usa toISOString).
    it('devuelve una copia a mediodia local del dia publicado', () => {
        setMobileCreateDate(new Date(2027, 0, 15, 23, 45));

        const leida = getMobileCreateDate();

        expect([leida?.getFullYear(), leida?.getMonth(), leida?.getDate(), leida?.getHours()]).toEqual([2027, 0, 15, 12]);
    });

    it('setMobileCreateDate(null) limpia la fecha', () => {
        setMobileCreateDate(new Date(2027, 0, 15, 12));
        setMobileCreateDate(null);

        expect(getMobileCreateDate()).toBeNull();
    });
});
