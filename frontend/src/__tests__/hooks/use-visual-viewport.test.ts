import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { useVisualViewport, KEYBOARD_THRESHOLD_PX } from '@/hooks/use-visual-viewport';

// Issue #326: con el teclado virtual abierto en movil, window.visualViewport
// se reduce. El hook expone altura, desplazamiento y si el teclado parece abierto.

type ViewportListener = (event?: unknown) => void;

interface FakeVisualViewport {
    height: number;
    width?: number;
    offsetTop: number;
    addEventListener: ReturnType<typeof vi.fn>;
    removeEventListener: ReturnType<typeof vi.fn>;
    // Dispara los listeners registrados para el evento indicado.
    emit: (type: 'resize' | 'scroll') => void;
}

const createFakeVisualViewport = (height: number, offsetTop = 0, width = 390): FakeVisualViewport => {
    const listeners = new Map<string, Set<ViewportListener>>();
    const vv: FakeVisualViewport = {
        height,
        width,
        offsetTop,
        addEventListener: vi.fn((type: string, listener: ViewportListener) => {
            if (!listeners.has(type)) listeners.set(type, new Set());
            listeners.get(type)!.add(listener);
        }),
        removeEventListener: vi.fn((type: string, listener: ViewportListener) => {
            listeners.get(type)?.delete(listener);
        }),
        emit: (type) => {
            listeners.get(type)?.forEach((listener) => listener({ type }));
        },
    };
    return vv;
};

const originalVisualViewport = window.visualViewport;
const originalInnerHeight = window.innerHeight;

const installVisualViewport = (value: unknown) => {
    Object.defineProperty(window, 'visualViewport', {
        configurable: true,
        writable: true,
        value,
    });
};

const setInnerHeight = (value: number) => {
    Object.defineProperty(window, 'innerHeight', {
        configurable: true,
        writable: true,
        value,
    });
};

describe('useVisualViewport (#326)', () => {
    let vv: FakeVisualViewport;

    beforeEach(() => {
        setInnerHeight(800);
        vv = createFakeVisualViewport(800, 0);
    });

    afterEach(() => {
        installVisualViewport(originalVisualViewport);
        setInnerHeight(originalInnerHeight);
        vi.restoreAllMocks();
    });

    it('KEYBOARD_THRESHOLD_PX vale 120 px', () => {
        // #326: umbral que separa la barra de direccion del teclado virtual
        expect(KEYBOARD_THRESHOLD_PX).toBe(120);
    });

    it('sin window.visualViewport devuelve valores neutros y no lanza', () => {
        // #326: navegadores sin visualViewport caen al comportamiento por defecto
        installVisualViewport(undefined);

        const { result } = renderHook(() => useVisualViewport());

        expect(result.current).toEqual({ height: null, offsetTop: 0, keyboardOpen: false });
    });

    it('con teclado cerrado expone altura completa y keyboardOpen false', () => {
        // #326: sin teclado la altura visual coincide con la del viewport
        installVisualViewport(vv);
        setInnerHeight(800);
        vv.height = 800;

        const { result } = renderHook(() => useVisualViewport());

        expect(result.current.height).toBe(800);
        expect(result.current.offsetTop).toBe(0);
        expect(result.current.keyboardOpen).toBe(false);
    });

    it('al dispararse resize con teclado abierto actualiza altura y keyboardOpen true', () => {
        // #326: al abrirse el teclado el visualViewport se reduce y el shell lo detecta
        installVisualViewport(vv);
        setInnerHeight(800);

        const { result } = renderHook(() => useVisualViewport());
        expect(result.current.keyboardOpen).toBe(false);

        act(() => {
            vv.height = 450;
            vv.emit('resize');
        });

        expect(result.current.height).toBe(450);
        expect(result.current.keyboardOpen).toBe(true);
        expect(vv.addEventListener).toHaveBeenCalledWith('resize', expect.any(Function));
    });

    it('con teclado abierto, al dispararse scroll actualiza offsetTop', () => {
        // #326 / #649: el offsetTop solo se publica con el teclado abierto
        installVisualViewport(vv);

        const { result } = renderHook(() => useVisualViewport());

        act(() => {
            vv.height = 450;
            vv.offsetTop = 40;
            vv.emit('resize');
        });
        expect(result.current.keyboardOpen).toBe(true);
        expect(result.current.offsetTop).toBe(40);

        act(() => {
            vv.offsetTop = 64;
            vv.emit('scroll');
        });

        expect(result.current.offsetTop).toBe(64);
        expect(vv.addEventListener).toHaveBeenCalledWith('scroll', expect.any(Function));
    });

    it('con teclado cerrado offsetTop se mantiene en 0 aunque visualViewport.offsetTop cambie', () => {
        // #649: sin teclado el desplazamiento del viewport visual no se publica
        installVisualViewport(vv);

        const { result } = renderHook(() => useVisualViewport());

        act(() => {
            vv.offsetTop = 64;
            vv.emit('scroll');
        });

        expect(result.current.keyboardOpen).toBe(false);
        expect(result.current.offsetTop).toBe(0);
    });

    it('con teclado cerrado un scroll que solo cambia offsetTop no provoca re-render', () => {
        // #649: los scroll del viewport visual sin teclado no deben re-renderizar el shell
        installVisualViewport(vv);

        let renders = 0;
        renderHook(() => {
            renders += 1;
            return useVisualViewport();
        });
        const rendersAfterMount = renders;

        act(() => {
            vv.offsetTop = 64;
            vv.emit('scroll');
            vv.offsetTop = 96;
            vv.emit('scroll');
        });

        expect(renders).toBe(rendersAfterMount);
    });

    it('una diferencia exacta igual al umbral no abre el teclado', () => {
        // #326: el criterio es estrictamente mayor que 120 px (innerHeight - height === 120 -> false)
        installVisualViewport(vv);
        setInnerHeight(800);
        vv.height = 800 - KEYBOARD_THRESHOLD_PX;

        const { result } = renderHook(() => useVisualViewport());

        expect(result.current.height).toBe(680);
        expect(result.current.keyboardOpen).toBe(false);
    });

    it('desmontar elimina los listeners de resize y scroll', () => {
        // #326: evita listeners huerfanos sobre visualViewport al desmontar la pantalla
        installVisualViewport(vv);

        const { unmount } = renderHook(() => useVisualViewport());
        unmount();

        expect(vv.removeEventListener).toHaveBeenCalledWith('resize', expect.any(Function));
        expect(vv.removeEventListener).toHaveBeenCalledWith('scroll', expect.any(Function));
    });
});

describe('useVisualViewport en PWA iOS (#366)', () => {
    const originalInnerWidth = window.innerWidth;
    let vv: FakeVisualViewport;

    beforeEach(() => {
        setInnerHeight(844);
        Object.defineProperty(window, 'innerWidth', { configurable: true, writable: true, value: 390 });
        vv = createFakeVisualViewport(844, 0, 390);
        installVisualViewport(vv);
    });

    afterEach(() => {
        installVisualViewport(originalVisualViewport);
        setInnerHeight(originalInnerHeight);
        Object.defineProperty(window, 'innerWidth', { configurable: true, writable: true, value: originalInnerWidth });
        vi.restoreAllMocks();
    });

    it('detecta keyboardOpen cuando window.innerHeight y vv.height se encogen juntos', () => {
        const { result } = renderHook(() => useVisualViewport());
        expect(result.current.keyboardOpen).toBe(false);

        act(() => {
            setInnerHeight(480);
            vv.height = 480;
            vv.emit('resize');
        });

        expect(result.current.height).toBe(480);
        expect(result.current.keyboardOpen).toBe(true);

        act(() => {
            setInnerHeight(844);
            vv.height = 844;
            vv.emit('resize');
        });

        expect(result.current.height).toBe(844);
        expect(result.current.keyboardOpen).toBe(false);
    });

    it('reacciona a window.resize y limpia el listener al desmontar', () => {
        const removeWindowListenerSpy = vi.spyOn(window, 'removeEventListener');
        const { result, unmount } = renderHook(() => useVisualViewport());

        act(() => {
            setInnerHeight(480);
            vv.height = 480;
            window.dispatchEvent(new Event('resize'));
        });

        expect(result.current.keyboardOpen).toBe(true);

        unmount();
        expect(removeWindowListenerSpy).toHaveBeenCalledWith('resize', expect.any(Function));
    });

    it('reinicia la altura de referencia al cambiar el ancho sin marcar teclado abierto', () => {
        const { result } = renderHook(() => useVisualViewport());

        act(() => {
            Object.defineProperty(window, 'innerWidth', { configurable: true, writable: true, value: 844 });
            vv.width = 844;
            setInnerHeight(390);
            vv.height = 390;
            vv.emit('resize');
        });

        expect(result.current.height).toBe(390);
        expect(result.current.keyboardOpen).toBe(false);
    });
});
