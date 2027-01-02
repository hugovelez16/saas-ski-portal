import { describe, expect, it } from 'vitest';
import { describeSaveError } from '@/components/work-log/save-error';

// #758: solo un error de red puede anunciarse como fallo de conexion; si el turno se guardo
// y falla el codigo del cliente, ese texto invitaria a reintentar y duplicarlo.

const NETWORK_TEXT = 'No se ha podido conectar con el servidor. Comprueba tu conexión.';
const FALLBACK = 'No se pudo guardar el turno.';

describe('describeSaveError', () => {
    it('sin respuesta y con codigo de axios indica la conexion', () => {
        const error = Object.assign(new Error('Network Error'), { code: 'ERR_NETWORK' });

        expect(describeSaveError(error, FALLBACK)).toBe(NETWORK_TEXT);
    });

    it('un error de codigo del cliente usa el texto por defecto', () => {
        expect(describeSaveError(new TypeError('x is undefined'), FALLBACK)).toBe(FALLBACK);
    });
});
