import { describe, it, expect } from 'vitest';
import { sanitizeCsvText, toDecimalComma } from '@/lib/csv';

describe('sanitizeCsvText', () => {
    it.each(['=1+1', '+34', '-2', '@SUM(A1)', '\tx', '\rx'])('antepone apostrofo a %j', (value) => {
        expect(sanitizeCsvText(value)).toBe(`'${value}`);
    });

    it('no cambia textos normales ni vacios', () => {
        expect(sanitizeCsvText('Clase de esqui - nivel 1')).toBe('Clase de esqui - nivel 1');
        expect(sanitizeCsvText('')).toBe('');
    });

    it('no toca los numeros', () => {
        expect(sanitizeCsvText(-5)).toBe(-5);
    });
});

describe('toDecimalComma', () => {
    it('usa coma decimal con dos decimales por defecto', () => {
        expect(toDecimalComma(12.5)).toBe('12,50');
        expect(toDecimalComma(-3)).toBe('-3,00');
        expect(toDecimalComma(4, 0)).toBe('4');
    });
});
