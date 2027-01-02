import { describe, expect, it, vi } from 'vitest';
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

    // #764: sin conexion del navegador, el error de red se describe como falta de conexion.
    it('error de red con navigator.onLine=false devuelve el texto de sin conexion', () => {
        const onLine = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
        try {
            const error = Object.assign(new Error('Network Error'), { code: 'ERR_NETWORK' });

            expect(describeSaveError(error, FALLBACK)).toBe(
                'Sin conexión. Comprueba tu conexión a internet e inténtalo de nuevo.',
            );
        } finally {
            onLine.mockRestore();
        }
    });
});
