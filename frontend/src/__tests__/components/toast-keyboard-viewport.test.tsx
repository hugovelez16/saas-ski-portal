import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, cleanup } from '@testing-library/react';
import { ToastProvider, ToastViewport } from '@/components/ui/toast';
import { useVisualViewport } from '@/hooks/use-visual-viewport';
import { useMobileLayout } from '@/hooks/use-mobile-layout';
import { useIsSmallScreen } from '@/hooks/use-is-small-screen';

vi.mock('@/hooks/use-visual-viewport', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@/hooks/use-visual-viewport')>()),
    useVisualViewport: vi.fn(),
}));

vi.mock('@/hooks/use-mobile-layout', () => ({
    useMobileLayout: vi.fn(),
}));

vi.mock('@/hooks/use-is-small-screen', () => ({
    useIsSmallScreen: vi.fn(),
}));

const VIEWPORT_HEIGHT = 800;

interface KeyboardState {
    height: number;
    offsetTop: number;
    keyboardOpen: boolean;
}

const setVisualViewport = (state: KeyboardState) => {
    vi.mocked(useVisualViewport).mockReturnValue(state as ReturnType<typeof useVisualViewport>);
};

const setLayout = (mobile: boolean, smallScreen: boolean) => {
    vi.mocked(useMobileLayout).mockReturnValue(mobile);
    vi.mocked(useIsSmallScreen).mockReturnValue(smallScreen);
};

const renderViewport = (style?: React.CSSProperties) => {
    const { container } = render(
        <ToastProvider>
            <ToastViewport style={style} />
        </ToastProvider>,
    );
    const viewport = container.querySelector<HTMLElement>('[data-toast-viewport]');
    if (!viewport) throw new Error('No se encontro el nodo [data-toast-viewport]');
    return viewport;
};

describe('ToastViewport con teclado virtual (#770)', () => {
    const originalInnerHeight = window.innerHeight;

    beforeEach(() => {
        Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: VIEWPORT_HEIGHT });
    });

    afterEach(() => {
        cleanup();
        vi.mocked(useVisualViewport).mockReset();
        vi.mocked(useMobileLayout).mockReset();
        vi.mocked(useIsSmallScreen).mockReset();
        Object.defineProperty(window, 'innerHeight', {
            configurable: true,
            writable: true,
            value: originalInnerHeight,
        });
    });

    // #770: sin teclado abierto el viewport no aplica estilo inline de teclado
    it.each([
        ['movil', true, false],
        ['escritorio', false, false],
        ['escritorio con pantalla pequena', false, true],
    ])('con teclado cerrado no inyecta transform ni maxHeight (%s)', (_label, mobile, smallScreen) => {
        setVisualViewport({ height: VIEWPORT_HEIGHT, offsetTop: 0, keyboardOpen: false });
        setLayout(mobile, smallScreen);

        const viewport = renderViewport();

        expect(viewport.style.transform).toBe('');
        expect(viewport.style.maxHeight).toBe('');
    });

    // #770: en movil el aviso se ancla arriba del viewport visual
    it('en movil con teclado abierto se desplaza a offsetTop y limita maxHeight a la altura visual', () => {
        setVisualViewport({ height: 400, offsetTop: 120, keyboardOpen: true });
        setLayout(true, false);

        const viewport = renderViewport();

        expect(viewport.style.transform).toBe('translateY(120px)');
        expect(viewport.style.maxHeight).toBe('400px');
    });

    // #770: pantalla pequena sin layout movil tambien ancla arriba
    it('en pantalla pequena con teclado abierto aplica el mismo anclaje superior que en movil', () => {
        setVisualViewport({ height: 400, offsetTop: 120, keyboardOpen: true });
        setLayout(false, true);

        const viewport = renderViewport();

        expect(viewport.style.transform).toBe('translateY(120px)');
        expect(viewport.style.maxHeight).toBe('400px');
    });

    // #770: en escritorio el aviso queda anclado abajo, por eso se calcula el desplazamiento negativo
    it('en escritorio con teclado abierto se ancla abajo: translateY negativo (altura - alto visual - offsetTop)', () => {
        setVisualViewport({ height: 400, offsetTop: 120, keyboardOpen: true });
        setLayout(false, false);

        const viewport = renderViewport();

        expect(viewport.style.transform).toBe('translateY(-280px)');
        expect(viewport.style.maxHeight).toBe('400px');
    });

    // #770: la prop style del consumidor se conserva junto al estilo de teclado
    it('conserva la prop style pasada al viewport junto al estilo de teclado', () => {
        setVisualViewport({ height: 400, offsetTop: 120, keyboardOpen: true });
        setLayout(true, false);

        const viewport = renderViewport({ marginLeft: '3px' });

        expect(viewport.style.marginLeft).toBe('3px');
        expect(viewport.style.transform).toBe('translateY(120px)');
        expect(viewport.style.maxHeight).toBe('400px');
    });
});
