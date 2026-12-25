// Issue #497: mensaje prefijado de soporte por WhatsApp con nombre y empresa opcionales.
import { describe, it, expect } from 'vitest';
import { buildSupportWhatsAppMessage } from '@/lib/landing-contact';

describe('buildSupportWhatsAppMessage (#497)', () => {
    it('incluye nombre y empresa cuando se reciben ambos', () => {
        expect(buildSupportWhatsAppMessage({ userName: 'Ana Pérez', companyName: 'Escuela Sierra' })).toBe(
            'Hola, necesito ayuda con Vesotel Jornadas. Soy Ana Pérez de Escuela Sierra.',
        );
    });

    it('solo nombre: omite la empresa', () => {
        expect(buildSupportWhatsAppMessage({ userName: 'Ana Pérez' })).toBe(
            'Hola, necesito ayuda con Vesotel Jornadas. Soy Ana Pérez.',
        );
    });

    it('solo empresa: omite el nombre', () => {
        expect(buildSupportWhatsAppMessage({ companyName: 'Escuela Sierra' })).toBe(
            'Hola, necesito ayuda con Vesotel Jornadas. Mi empresa es Escuela Sierra.',
        );
    });

    it('sin nombre ni empresa: mensaje generico', () => {
        expect(buildSupportWhatsAppMessage({})).toBe('Hola, necesito ayuda con Vesotel Jornadas.');
    });
});
