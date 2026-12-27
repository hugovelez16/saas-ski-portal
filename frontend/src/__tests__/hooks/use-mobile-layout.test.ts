import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { useMobileLayout, MOBILE_LAYOUT_QUERY } from '@/hooks/use-mobile-layout';

// Issue #301: el shell movil se activa solo en orientacion vertical y ancho
// menor de 1024 px. El hook expone esa condicion como booleano.

type ChangeListener = (event: { matches: boolean }) => void;

interface FakeMediaQueryList {
    matches: boolean;
    media: string;
    addEventListener: ReturnType<typeof vi.fn>;
    removeEventListener: ReturnType<typeof vi.fn>;
    // Dispara el evento `change` registrado con addEventListener.
    emitChange: (matches: boolean) => void;
}

const createMediaQueryList = (media: string, matches: boolean): FakeMediaQueryList => {
    const listeners = new Set<ChangeListener>();
    const mql: FakeMediaQueryList = {
        matches,
        media,
        addEventListener: vi.fn((type: string, listener: ChangeListener) => {
            if (type === 'change') listeners.add(listener);
        }),
        removeEventListener: vi.fn((type: string, listener: ChangeListener) => {
            if (type === 'change') listeners.delete(listener);
        }),
        emitChange: (next: boolean) => {
            mql.matches = next;
            listeners.forEach((listener) => listener({ matches: next }));
        },
    };
    return mql;
};

const originalMatchMedia = window.matchMedia;

const installMatchMedia = (value: unknown) => {
    Object.defineProperty(window, 'matchMedia', {
        configurable: true,
        writable: true,
        value,
    });
};

describe('useMobileLayout (#301)', () => {
    let mql: FakeMediaQueryList;

    beforeEach(() => {
        mql = createMediaQueryList(MOBILE_LAYOUT_QUERY, false);
    });

    afterEach(() => {
        installMatchMedia(originalMatchMedia);
        vi.restoreAllMocks();
    });

    it('MOBILE_LAYOUT_QUERY exige vertical estrecho o telefono horizontal tactil', () => {
        // #301, #562: consulta exacta del contrato del shell movil (vertical, o horizontal de telefono con puntero tactil)
        expect(MOBILE_LAYOUT_QUERY).toBe(
            '(orientation: portrait) and (max-width: 1023px), (orientation: landscape) and (max-width: 1023px) and (max-height: 500px) and (pointer: coarse)',
        );
    });

    it('devuelve true cuando la media query coincide', () => {
        // #301: pantalla vertical y estrecha
        mql.matches = true;
        installMatchMedia(vi.fn(() => mql));

        const { result } = renderHook(() => useMobileLayout());

        expect(result.current).toBe(true);
    });

    it('devuelve false cuando la media query no coincide', () => {
        // #301: escritorio o pantalla horizontal no usa el shell movil
        mql.matches = false;
        installMatchMedia(vi.fn(() => mql));

        const { result } = renderHook(() => useMobileLayout());

        expect(result.current).toBe(false);
    });

    it('consulta window.matchMedia con la query exacta', () => {
        // #301: la query no puede cambiar sin que cambie el contrato
        const matchMediaMock = vi.fn(() => mql);
        installMatchMedia(matchMediaMock);

        renderHook(() => useMobileLayout());

        expect(matchMediaMock).toHaveBeenCalledWith(
            '(orientation: portrait) and (max-width: 1023px), (orientation: landscape) and (max-width: 1023px) and (max-height: 500px) and (pointer: coarse)',
        );
    });

    it('pasa a true cuando el listener change recibe matches=true', () => {
        // #301: al rotar o redimensionar el dispositivo el shell reacciona sin recargar
        installMatchMedia(vi.fn(() => mql));

        const { result } = renderHook(() => useMobileLayout());
        expect(result.current).toBe(false);

        act(() => {
            mql.emitChange(true);
        });

        expect(result.current).toBe(true);
        expect(mql.addEventListener).toHaveBeenCalledWith('change', expect.any(Function));
    });

    it('se desuscribe del evento change al desmontar', () => {
        // #301: evita listeners huerfanos al desmontar el layout
        installMatchMedia(vi.fn(() => mql));

        const { unmount } = renderHook(() => useMobileLayout());
        unmount();

        expect(mql.removeEventListener).toHaveBeenCalledWith('change', expect.any(Function));
    });

    it('devuelve false si window.matchMedia no es una funcion', () => {
        // #301: entornos sin matchMedia (jsdom antiguo, SSR) caen al modo escritorio
        installMatchMedia(undefined);

        const { result } = renderHook(() => useMobileLayout());

        expect(result.current).toBe(false);
    });
});
