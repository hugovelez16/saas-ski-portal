import { describe, it, expect } from 'vitest';
import {
    CONTACT_EMAIL,
    CUSTOM_PLAN_MESSAGE,
    CUSTOM_PLAN_SUBJECT,
    MONITOR_CONTACT_MESSAGE,
    MONITOR_WAITLIST_MESSAGE,
    MONITOR_WAITLIST_SUBJECT,
    buildMailtoUrl,
    buildWhatsAppUrl,
} from '@/lib/landing-contact';

describe('buildWhatsAppUrl', () => {
    const message = `${MONITOR_CONTACT_MESSAGE}\nEscuela: Esquí & Nieve #1`;
    const url = buildWhatsAppUrl(message);

    it('empieza por el numero de WhatsApp y el parametro text', () => {
        expect(url.startsWith('https://wa.me/34685710117?text=')).toBe(true);
    });

    it('codifica el texto sin caracteres que rompan la URL', () => {
        const query = url.slice('https://wa.me/34685710117?text='.length);
        expect(query).toContain('Esqu%C3%AD%20%26%20Nieve%20%231');
        expect(query).toContain('%0A');
        expect(query).not.toMatch(/[&# \n]/);
    });

    it('al decodificar el texto se recupera el mensaje original', () => {
        const query = url.slice('https://wa.me/34685710117?text='.length);
        expect(decodeURIComponent(query)).toBe(message);
    });
});

describe('buildMailtoUrl', () => {
    it('usa el correo de contacto, el asunto y el cuerpo codificados para consultar Pista Negra', () => {
        const url = buildMailtoUrl(CUSTOM_PLAN_SUBJECT, CUSTOM_PLAN_MESSAGE);
        expect(url.startsWith(
            `mailto:${CONTACT_EMAIL}?subject=Consulta%20sobre%20el%20plan%20Pista%20Negra&body=`,
        )).toBe(true);
        const body = url.slice(url.indexOf('&body=') + '&body='.length);
        expect(decodeURIComponent(body)).toBe(CUSTOM_PLAN_MESSAGE);
    });

    it('codifica las tildes y los saltos de linea CRLF de la lista de espera', () => {
        const url = buildMailtoUrl(MONITOR_WAITLIST_SUBJECT, MONITOR_WAITLIST_MESSAGE);
        expect(url).toContain('%C3%B3');
        expect(url).toContain('%0D%0A');
        const body = decodeURIComponent(url.slice(url.indexOf('&body=') + '&body='.length));
        expect(body).not.toMatch(/(?<!\r)\n/);
        expect(url.startsWith(`mailto:${CONTACT_EMAIL}?subject=`)).toBe(true);
    });
});
