import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { act, render } from '@testing-library/react';
import { useRef } from 'react';
import {
    useScrollRestoration,
    saveScrollPosition,
    getScrollPosition,
    clearScrollPositions,
    markBackNavigation,
    clearBackNavigation,
} from './use-scroll-restoration';

// Issue #645: restaurar la posicion de scroll del contenedor movil al volver atras.
// Limites de jsdom: no hay layout ni scroll real. scrollTop se simula con un accesor que
// acepta valores hasta `max` (simula un contenido que aun no ha crecido). El tiempo se
// controla con fake timers (rAF y Date incluidos) para que los reintentos sean deterministas.
// La navegacion "atras" se indica con markBackNavigation() (o con popstate del navegador).

function Scroller({ id }: { id: string }) {
    const ref = useRef<HTMLDivElement>(null);
    useScrollRestoration(ref, id);
    return <div ref={ref} data-testid="scroller" />;
}

function mockScrollTop(el: HTMLElement, maxScroll = Number.POSITIVE_INFINITY) {
    let value = 0;
    let max = maxScroll;
    Object.defineProperty(el, 'scrollTop', {
        configurable: true,
        get: () => value,
        set: (next: number) => {
            value = Math.max(0, Math.min(next, max));
        },
    });
    return {
        setMax: (next: number) => {
            max = next;
        },
    };
}

function setup(id: string, maxScroll?: number) {
    const utils = render(<Scroller id={id} />);
    const el = utils.getByTestId('scroller');
    const control = mockScrollTop(el, maxScroll);
    return { ...utils, el, control };
}

describe('almacen de posiciones de scroll (#645)', () => {
    beforeEach(() => {
        clearScrollPositions();
    });

    it('devuelve undefined para una clave sin guardar', () => {
        expect(getScrollPosition('/list')).toBeUndefined();
    });

    it('guarda y recupera la posicion por clave', () => {
        saveScrollPosition('/list', 320);
        expect(getScrollPosition('/list')).toBe(320);
    });

    it('sobrescribe la posicion anterior de la misma clave', () => {
        saveScrollPosition('/list', 320);
        saveScrollPosition('/list', 80);
        expect(getScrollPosition('/list')).toBe(80);
    });

    it('clearScrollPositions borra todas las claves', () => {
        saveScrollPosition('/list', 320);
        saveScrollPosition('/dashboard', 10);
        clearScrollPositions();
        expect(getScrollPosition('/list')).toBeUndefined();
        expect(getScrollPosition('/dashboard')).toBeUndefined();
    });
});

describe('useScrollRestoration (#645)', () => {
    beforeEach(() => {
        vi.useFakeTimers({
            toFake: ['setTimeout', 'clearTimeout', 'requestAnimationFrame', 'cancelAnimationFrame', 'Date'],
        });
        clearScrollPositions();
        clearBackNavigation();
    });

    afterEach(() => {
        vi.useRealTimers();
        clearBackNavigation();
    });

    // Guarda la posicion mientras el usuario se desplaza (evento scroll, con frame diferido).
    it('guarda la posicion de scroll bajo la clave actual al desplazarse', () => {
        const { el } = setup('/list');
        el.scrollTop = 420;
        act(() => {
            el.dispatchEvent(new Event('scroll'));
        });
        act(() => {
            vi.runOnlyPendingTimers();
        });
        expect(getScrollPosition('/list')).toBe(420);
    });

    // Criterio #645: al volver atras se recupera la posicion de la lista.
    it('tras markBackNavigation restaura la posicion guardada al volver a la clave', () => {
        const { el, rerender } = setup('/list');
        el.scrollTop = 300;

        rerender(<Scroller id="/list/42" />);
        expect(getScrollPosition('/list')).toBe(300);
        expect(el.scrollTop).toBe(0);

        markBackNavigation();
        rerender(<Scroller id="/list" />);
        expect(el.scrollTop).toBe(300);
    });

    // Criterio #645: al volver atras con el boton del navegador (popstate) se recupera la posicion.
    it('popstate antes de volver a la clave anterior restaura la posicion guardada', () => {
        const { el, rerender } = setup('/list');
        el.scrollTop = 300;

        rerender(<Scroller id="/list/42" />);
        expect(el.scrollTop).toBe(0);

        act(() => {
            window.dispatchEvent(new PopStateEvent('popstate'));
        });
        rerender(<Scroller id="/list" />);
        expect(el.scrollTop).toBe(300);
    });

    // La marca de back se consume en el primer cambio de clave: la navegacion siguiente empieza arriba
    // aunque la clave de destino tenga posicion guardada.
    it('la marca de back se consume: la siguiente navegacion normal pone scrollTop a 0', () => {
        const { el, rerender } = setup('/list');
        el.scrollTop = 300;

        rerender(<Scroller id="/list/42" />);
        el.scrollTop = 80;

        markBackNavigation();
        rerender(<Scroller id="/list" />);
        expect(el.scrollTop).toBe(300);
        expect(getScrollPosition('/list/42')).toBe(80);

        rerender(<Scroller id="/list/42" />);
        expect(el.scrollTop).toBe(0);
    });

    // Criterio #645: una navegacion hacia delante empieza arriba, aunque haya posicion guardada.
    it('sin marca de back pone scrollTop a 0 aunque la clave tenga posicion guardada', () => {
        const { el, rerender } = setup('/list');
        el.scrollTop = 300;

        rerender(<Scroller id="/list/42" />);

        el.scrollTop = 150;
        rerender(<Scroller id="/list" />);
        expect(el.scrollTop).toBe(0);
        expect(getScrollPosition('/list')).toBe(300);
    });

    it('tras markBackNavigation y sin posicion guardada pone scrollTop a 0', () => {
        const { el, rerender } = setup('/list');
        el.scrollTop = 200;

        markBackNavigation();
        rerender(<Scroller id="/nueva-ruta" />);
        expect(el.scrollTop).toBe(0);
    });

    // La posicion de la clave que se abandona queda guardada para un futuro back.
    it('guarda la posicion de la clave anterior al cambiar de clave', () => {
        const { el, rerender } = setup('/list');
        el.scrollTop = 500;

        rerender(<Scroller id="/list/42" />);
        expect(getScrollPosition('/list')).toBe(500);
    });

    // El contenido puede tardar en renderizarse: el scroll se reintenta cada frame hasta el objetivo.
    // El tope se aplica despues de guardar la posicion (300) para que la restauracion
    // reciba 300 pero el contenido aun no permita llegar.
    it('reintenta el restaurado mientras el contenido crece', () => {
        const { el, rerender, control } = setup('/list');
        el.scrollTop = 300;

        rerender(<Scroller id="/list/42" />);
        expect(getScrollPosition('/list')).toBe(300);

        control.setMax(100);
        markBackNavigation();
        rerender(<Scroller id="/list" />);
        expect(el.scrollTop).toBe(100);

        control.setMax(1000);
        act(() => {
            vi.advanceTimersByTime(16);
        });
        expect(el.scrollTop).toBe(300);
    });

    // Tras RESTORE_TIMEOUT_MS (1000 ms) el reintento se abandona aunque el contenido crezca despues.
    it('deja de reintentar el restaurado tras 1000 ms', () => {
        const { el, rerender, control } = setup('/list');
        el.scrollTop = 300;

        rerender(<Scroller id="/list/42" />);

        control.setMax(100);
        markBackNavigation();
        rerender(<Scroller id="/list" />);
        expect(el.scrollTop).toBe(100);

        act(() => {
            vi.advanceTimersByTime(1500);
        });
        control.setMax(1000);
        act(() => {
            vi.advanceTimersByTime(100);
        });
        expect(el.scrollTop).toBe(100);
    });
});
