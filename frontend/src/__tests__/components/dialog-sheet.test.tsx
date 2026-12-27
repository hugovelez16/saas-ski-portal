import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, act, cleanup, createEvent } from '@testing-library/react';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';

// #644: en pantalla pequena el DialogContent se convierte en hoja inferior.
const MOBILE_WIDTH = 390;
const DESKTOP_WIDTH = 1024;
const MOBILE_QUERY = '(max-width: 639px)';

interface DialogSheetProps {
    variant?: 'sheet' | 'alert';
    dismissOutside?: boolean | 'if-untouched';
    bodyClassName?: string;
    className?: string;
}

const originalMatchMedia = Object.getOwnPropertyDescriptor(window, 'matchMedia');
const originalVisualViewport = Object.getOwnPropertyDescriptor(window, 'visualViewport');

// jsdom no implementa matchMedia: se simula el ancho de la ventana para la query de pantalla pequena.
function stubViewport(width: number) {
    Object.defineProperty(window, 'matchMedia', {
        configurable: true,
        writable: true,
        value: vi.fn((query: string) => ({
            matches: query === MOBILE_QUERY ? width <= 639 : false,
            media: query,
            onchange: null,
            addEventListener: vi.fn(),
            removeEventListener: vi.fn(),
            addListener: vi.fn(),
            removeListener: vi.fn(),
            dispatchEvent: vi.fn(() => false),
        })),
    });
}

function restoreGlobals() {
    if (originalMatchMedia) {
        Object.defineProperty(window, 'matchMedia', originalMatchMedia);
    } else {
        delete (window as { matchMedia?: unknown }).matchMedia;
    }
    if (originalVisualViewport) {
        Object.defineProperty(window, 'visualViewport', originalVisualViewport);
    } else {
        delete (window as { visualViewport?: unknown }).visualViewport;
    }
}

// Radix registra el listener de "fuera" en diferido (setTimeout 0).
async function flushTimers() {
    await act(async () => {
        await new Promise((resolve) => setTimeout(resolve, 0));
    });
}

function renderDialog(props: DialogSheetProps = {}, onOpenChange = vi.fn()) {
    const utils = render(
        <Dialog open onOpenChange={onOpenChange}>
            <DialogContent {...props}>
                <DialogHeader>
                    <DialogTitle>Turno de prueba</DialogTitle>
                </DialogHeader>
                <p>Contenido del dialogo</p>
                <input aria-label="Notas" />
            </DialogContent>
        </Dialog>,
    );
    return { ...utils, onOpenChange };
}

async function clickOutside() {
    await flushTimers();
    fireEvent.pointerDown(document.body);
}

// jsdom no conserva touches/changedTouches pasados como objetos simples: se fijan a mano en el evento.
function dispatchTouch(
    type: 'touchStart' | 'touchMove' | 'touchEnd',
    element: Element,
    clientY: number,
) {
    const event = createEvent[type](element);
    const points = [{ clientX: 100, clientY }];
    Object.defineProperty(event, 'touches', { value: points });
    Object.defineProperty(event, 'changedTouches', { value: points });
    fireEvent(element, event);
}

// Gesto vertical sobre el elemento indicado (touchstart, touchmove, touchend).
function swipeDown(element: Element, dy: number) {
    dispatchTouch('touchStart', element, 100);
    dispatchTouch('touchMove', element, 100 + dy);
    dispatchTouch('touchEnd', element, 100 + dy);
}

describe('DialogContent como hoja inferior en pantalla pequena (#644)', () => {
    beforeEach(() => {
        Object.defineProperty(window, 'visualViewport', { configurable: true, writable: true, value: undefined });
        stubViewport(MOBILE_WIDTH);
    });

    afterEach(() => {
        cleanup();
        restoreGlobals();
    });

    // #644: variant sheet en 390px usa clases de hoja inferior a ancho completo, no el centrado
    it('variant sheet en 390px usa clases de hoja inferior y no el centrado', () => {
        renderDialog();

        const dialog = screen.getByRole('dialog');
        expect(dialog).toHaveClass(
            'bottom-0',
            'left-0',
            'w-full',
            'max-w-none',
            'rounded-t-2xl',
            'max-h-[calc(100dvh-2rem)]',
            'overflow-hidden',
            'flex',
            'flex-col',
        );
        expect(dialog.className).not.toContain('top-[50%]');
    });

    // #644: la hoja anima entrada y salida desde abajo, respetando prefers-reduced-motion
    it('la hoja anima entrada y salida desde abajo con motion-safe', () => {
        renderDialog();

        const dialog = screen.getByRole('dialog');
        expect(dialog.className).toContain('motion-safe:slide-in-from-bottom');
        expect(dialog.className).toContain('motion-safe:slide-out-to-bottom');
    });

    // #644: handle visible y cuerpo desplazable con safe-area; el boton Cerrar queda fuera del cuerpo
    it('muestra handle y un cuerpo desplazable con safe-area; los hijos van en el cuerpo y Cerrar queda fuera', () => {
        renderDialog();

        expect(screen.getByTestId('dialog-handle')).toBeInTheDocument();

        const body = screen.getByTestId('dialog-body');
        expect(body).toHaveClass('overflow-y-auto', 'overscroll-contain');
        expect(body.className).toContain('env(safe-area-inset-bottom)');
        expect(body.contains(screen.getByText('Contenido del dialogo'))).toBe(true);

        const closeButton = screen.getByRole('button', { name: 'Cerrar' });
        expect(body.contains(closeButton)).toBe(false);
    });

    // #644: bodyClassName se aplica al cuerpo sin perder su desplazamiento
    it('bodyClassName se aplica al cuerpo y conserva overflow-y-auto', () => {
        renderDialog({ bodyClassName: 'pb-8 custom-body-test' });

        const body = screen.getByTestId('dialog-body');
        expect(body).toHaveClass('pb-8', 'custom-body-test', 'overflow-y-auto');
    });

    // #644: las clases del llamador no rompen la hoja; ganan las de hoja
    it('las clases propias del llamador (max-w-md, max-h-[90vh], overflow-y-auto) no rompen la hoja', () => {
        renderDialog({ className: 'max-w-md max-h-[90vh] overflow-y-auto' });

        const dialog = screen.getByRole('dialog');
        expect(dialog).toHaveClass('max-w-none', 'max-h-[calc(100dvh-2rem)]', 'overflow-hidden', 'bottom-0', 'w-full');
        expect(dialog).not.toHaveClass('max-w-md');
        expect(dialog).not.toHaveClass('max-h-[90vh]');
        expect(dialog.className).not.toContain('top-[50%]');
    });

    // #644: variant alert conserva el centrado aunque la pantalla sea pequena
    it('variant alert en 390px mantiene el centrado, sin handle ni slide-in-from-bottom', () => {
        renderDialog({ variant: 'alert' });

        const dialog = screen.getByRole('dialog');
        expect(dialog).toHaveClass('left-[50%]', 'top-[50%]');
        expect(dialog.className).not.toContain('slide-in-from-bottom');
        expect(screen.queryByTestId('dialog-handle')).toBeNull();
    });
});

describe('DialogContent en pantalla de escritorio (#644)', () => {
    beforeEach(() => {
        Object.defineProperty(window, 'visualViewport', { configurable: true, writable: true, value: undefined });
        stubViewport(DESKTOP_WIDTH);
    });

    afterEach(() => {
        cleanup();
        restoreGlobals();
    });

    // #644: en 1024px se mantiene el centrado actual, sin handle ni animacion de hoja
    it('en 1024px usa el centrado actual, sin handle ni slide-in-from-bottom', () => {
        renderDialog();

        const dialog = screen.getByRole('dialog');
        expect(dialog).toHaveClass('left-[50%]', 'top-[50%]');
        expect(dialog.className).not.toContain('slide-in-from-bottom');
        expect(screen.queryByTestId('dialog-handle')).toBeNull();
    });
});

describe('DialogContent: cierre al tocar fuera en la hoja movil (#644)', () => {
    beforeEach(() => {
        Object.defineProperty(window, 'visualViewport', { configurable: true, writable: true, value: undefined });
        stubViewport(MOBILE_WIDTH);
    });

    afterEach(() => {
        cleanup();
        restoreGlobals();
    });

    // #644: dismissOutside por defecto (true) cierra al tocar fuera
    it('por defecto, tocar fuera llama a onOpenChange(false)', async () => {
        const { onOpenChange } = renderDialog();

        await clickOutside();

        expect(onOpenChange).toHaveBeenCalledWith(false);
    });

    // #644: dismissOutside=false impide cerrar al tocar fuera
    it('con dismissOutside={false}, tocar fuera no llama a onOpenChange(false)', async () => {
        const { onOpenChange } = renderDialog({ dismissOutside: false });

        await clickOutside();

        expect(onOpenChange).not.toHaveBeenCalledWith(false);
    });

    // #644: "if-untouched" cierra al tocar fuera si no se ha escrito nada
    it('con "if-untouched" sin escribir, tocar fuera cierra', async () => {
        const { onOpenChange } = renderDialog({ dismissOutside: 'if-untouched' });

        await clickOutside();

        expect(onOpenChange).toHaveBeenCalledWith(false);
    });

    // #644: "if-untouched" no cierra al tocar fuera tras escribir (evento change)
    it('con "if-untouched" tras escribir (change), tocar fuera no cierra', async () => {
        const { onOpenChange } = renderDialog({ dismissOutside: 'if-untouched' });
        const input = screen.getByRole('textbox', { name: 'Notas' });

        fireEvent.change(input, { target: { value: 'Ana' } });
        await clickOutside();

        expect(onOpenChange).not.toHaveBeenCalledWith(false);
    });

    // #644: "if-untouched" no cierra al tocar fuera tras escribir (evento input)
    it('con "if-untouched" tras escribir (input), tocar fuera no cierra', async () => {
        const { onOpenChange } = renderDialog({ dismissOutside: 'if-untouched' });
        const input = screen.getByRole('textbox', { name: 'Notas' });

        fireEvent.input(input, { target: { value: 'Ana' } });
        await clickOutside();

        expect(onOpenChange).not.toHaveBeenCalledWith(false);
    });

    // #644: Escape siempre cierra, tambien con dismissOutside=false
    it('Escape cierra aunque dismissOutside sea false', async () => {
        const { onOpenChange } = renderDialog({ dismissOutside: false });
        await flushTimers();

        fireEvent.keyDown(document, { key: 'Escape' });

        expect(onOpenChange).toHaveBeenCalledWith(false);
    });

    // #644: Escape siempre cierra, tambien con "if-untouched" tras escribir
    it('Escape cierra con "if-untouched" aunque ya se haya escrito', async () => {
        const { onOpenChange } = renderDialog({ dismissOutside: 'if-untouched' });
        await flushTimers();
        fireEvent.input(screen.getByRole('textbox', { name: 'Notas' }), { target: { value: 'Ana' } });

        fireEvent.keyDown(document, { key: 'Escape' });

        expect(onOpenChange).toHaveBeenCalledWith(false);
    });
});

describe('DialogContent: deslizar hacia abajo para cerrar la hoja movil (#644)', () => {
    beforeEach(() => {
        Object.defineProperty(window, 'visualViewport', { configurable: true, writable: true, value: undefined });
        stubViewport(MOBILE_WIDTH);
    });

    afterEach(() => {
        cleanup();
        restoreGlobals();
    });

    // #644: deslizar 200px hacia abajo cierra la hoja por defecto
    it('deslizar 200px hacia abajo cierra la hoja', () => {
        const { onOpenChange } = renderDialog();

        swipeDown(screen.getByRole('dialog'), 200);

        expect(onOpenChange).toHaveBeenCalledWith(false);
    });

    // #644: un gesto corto no cierra la hoja
    it('un gesto corto (30px) no cierra la hoja', () => {
        const { onOpenChange } = renderDialog();

        swipeDown(screen.getByRole('dialog'), 30);

        expect(onOpenChange).not.toHaveBeenCalledWith(false);
    });

    // #644: dismissOutside=false tambien impide cerrar con el gesto
    it('con dismissOutside={false}, deslizar no cierra la hoja', () => {
        const { onOpenChange } = renderDialog({ dismissOutside: false });

        swipeDown(screen.getByRole('dialog'), 200);

        expect(onOpenChange).not.toHaveBeenCalledWith(false);
    });

    // #644: "if-untouched" sin escribir permite cerrar deslizando
    it('con "if-untouched" sin escribir, deslizar cierra la hoja', () => {
        const { onOpenChange } = renderDialog({ dismissOutside: 'if-untouched' });

        swipeDown(screen.getByRole('dialog'), 200);

        expect(onOpenChange).toHaveBeenCalledWith(false);
    });

    // #644: "if-untouched" tras escribir no permite cerrar deslizando
    it('con "if-untouched" tras escribir, deslizar no cierra la hoja', () => {
        const { onOpenChange } = renderDialog({ dismissOutside: 'if-untouched' });
        fireEvent.input(screen.getByRole('textbox', { name: 'Notas' }), { target: { value: 'Ana' } });

        swipeDown(screen.getByRole('dialog'), 200);

        expect(onOpenChange).not.toHaveBeenCalledWith(false);
    });

    // #644: un gesto que empieza en contenido ya desplazado no cierra (no roba el scroll)
    it('un gesto que empieza en un contenedor con scrollTop > 0 no cierra la hoja', () => {
        const { onOpenChange } = renderDialog();
        const body = screen.getByTestId('dialog-body');
        Object.defineProperty(body, 'scrollTop', { configurable: true, value: 40 });

        swipeDown(body, 200);

        expect(onOpenChange).not.toHaveBeenCalledWith(false);
    });
});
