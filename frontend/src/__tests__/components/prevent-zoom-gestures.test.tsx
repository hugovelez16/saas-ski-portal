import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, cleanup } from '@testing-library/react';
import fs from 'node:fs';
import path from 'node:path';
import { PreventZoomGestures } from '@/components/prevent-zoom-gestures';

// Issue #742: iOS Safari amplia la pagina con gestos de pellizco (gesturestart/gesturechange).
// El componente cliente los cancela en document mientras esta montado.

const LAYOUT = path.resolve(process.cwd(), 'src/app/layout.tsx');

function dispatchGesture(type: 'gesturestart' | 'gesturechange'): Event {
    const event = new Event(type, { cancelable: true, bubbles: true });
    document.dispatchEvent(event);
    return event;
}

afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
});

describe('PreventZoomGestures (#742)', () => {
    // Issue #742, criterio de gestos: el gesto de pellizco de iOS no amplia la pagina.
    it('cancela gesturestart mientras esta montado', () => {
        render(<PreventZoomGestures />);
        const event = dispatchGesture('gesturestart');
        expect(event.defaultPrevented).toBe(true);
    });

    // Issue #742, criterio de gestos: tambien se cancela gesturechange, que iOS emite durante el pellizco.
    it('cancela gesturechange mientras esta montado', () => {
        render(<PreventZoomGestures />);
        const event = dispatchGesture('gesturechange');
        expect(event.defaultPrevented).toBe(true);
    });

    // Issue #742, criterio de gestos: el listener debe ser no pasivo para poder llamar a preventDefault.
    it('registra los listeners de gesto en document con { passive: false }', () => {
        const spy = vi.spyOn(document, 'addEventListener');
        render(<PreventZoomGestures />);
        for (const type of ['gesturestart', 'gesturechange']) {
            expect(spy).toHaveBeenCalledWith(type, expect.any(Function), { passive: false });
        }
    });

    // Issue #742, criterio de gestos: al desmontar se retiran los listeners; el componente no deja efectos.
    it('deja de cancelar los gestos tras desmontar', () => {
        const { unmount } = render(<PreventZoomGestures />);
        unmount();
        expect(dispatchGesture('gesturestart').defaultPrevented).toBe(false);
        expect(dispatchGesture('gesturechange').defaultPrevented).toBe(false);
    });

    // Issue #742, criterio de gestos: el componente no renderiza nada en el DOM.
    it('no renderiza nada', () => {
        const { container } = render(<PreventZoomGestures />);
        expect(container.innerHTML).toBe('');
    });
});

describe('layout.tsx monta PreventZoomGestures (#742)', () => {
    const source = fs.readFileSync(LAYOUT, 'utf8');

    // Issue #742, criterio de gestos: el componente se importa en el layout raiz.
    it('importa PreventZoomGestures desde @/components/prevent-zoom-gestures', () => {
        expect(source).toMatch(
            /import\s*\{[^}]*\bPreventZoomGestures\b[^}]*\}\s*from\s*["']@\/components\/prevent-zoom-gestures["']/,
        );
    });

    // Issue #742, criterio de gestos: y se renderiza en el arbol de la aplicacion.
    it('renderiza <PreventZoomGestures />', () => {
        expect(source).toMatch(/<PreventZoomGestures\s*\/>/);
    });
});
