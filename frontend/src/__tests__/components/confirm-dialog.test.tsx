import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, act, cleanup, waitFor } from '@testing-library/react';
import { useConfirm } from '@/components/ui/confirm-dialog';

// #644: useConfirm sustituye a window.confirm por un dialogo propio que resuelve una promesa.
const MOBILE_QUERY = '(max-width: 639px)';
const originalMatchMedia = Object.getOwnPropertyDescriptor(window, 'matchMedia');
const originalVisualViewport = Object.getOwnPropertyDescriptor(window, 'visualViewport');

interface HarnessOptions {
    title: string;
    description?: string;
    confirmLabel?: string;
    destructive?: boolean;
}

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

function Harness({ options, onResolved }: { options: HarnessOptions; onResolved: (value: boolean) => void }) {
    const { confirm, confirmDialog } = useConfirm();
    return (
        <>
            <button type="button" onClick={() => void confirm(options).then(onResolved)}>
                Abrir confirmacion
            </button>
            {confirmDialog}
        </>
    );
}

function openConfirm() {
    fireEvent.click(screen.getByRole('button', { name: 'Abrir confirmacion' }));
}

describe('useConfirm (#644)', () => {
    beforeEach(() => {
        Object.defineProperty(window, 'visualViewport', { configurable: true, writable: true, value: undefined });
        stubViewport(390);
    });

    afterEach(() => {
        cleanup();
        restoreGlobals();
    });

    // #644: muestra titulo, descripcion y los botones por defecto
    it('muestra titulo, descripcion y los botones Cancelar y Eliminar por defecto', () => {
        render(
            <Harness
                options={{ title: 'Eliminar turno', description: 'Esta accion no se puede deshacer.' }}
                onResolved={vi.fn()}
            />,
        );

        openConfirm();

        expect(screen.getByRole('dialog', { name: 'Eliminar turno' })).toBeInTheDocument();
        expect(screen.getByText('Esta accion no se puede deshacer.')).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Cancelar' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Eliminar' })).toBeInTheDocument();
    });

    // #644: confirmLabel sustituye el texto del boton de confirmar
    it('confirmLabel sustituye el texto del boton de confirmar', () => {
        render(<Harness options={{ title: 'Quitar del equipo', confirmLabel: 'Quitar' }} onResolved={vi.fn()} />);

        openConfirm();

        expect(screen.getByRole('button', { name: 'Quitar' })).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: 'Eliminar' })).toBeNull();
    });

    // #644: destructive por defecto (true) da estilo destructivo al boton de confirmar
    it('destructive por defecto aplica estilo destructivo y destructive={false} no', () => {
        const { unmount } = render(<Harness options={{ title: 'Eliminar turno' }} onResolved={vi.fn()} />);
        openConfirm();
        expect(screen.getByRole('button', { name: 'Eliminar' }).className).toMatch(/destructive/);
        unmount();

        render(
            <Harness
                options={{ title: 'Continuar', confirmLabel: 'Continuar', destructive: false }}
                onResolved={vi.fn()}
            />,
        );
        openConfirm();
        expect(screen.getByRole('button', { name: 'Continuar' }).className).not.toMatch(/destructive/);
    });

    // #644: pulsar el boton de confirmar resuelve true
    it('pulsar Eliminar resuelve la promesa con true', async () => {
        const onResolved = vi.fn();
        render(<Harness options={{ title: 'Eliminar turno' }} onResolved={onResolved} />);

        openConfirm();
        fireEvent.click(screen.getByRole('button', { name: 'Eliminar' }));

        await waitFor(() => expect(onResolved).toHaveBeenCalledWith(true));
        expect(onResolved).toHaveBeenCalledTimes(1);
    });

    // #644: pulsar Cancelar resuelve false
    it('pulsar Cancelar resuelve la promesa con false', async () => {
        const onResolved = vi.fn();
        render(<Harness options={{ title: 'Eliminar turno' }} onResolved={onResolved} />);

        openConfirm();
        fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }));

        await waitFor(() => expect(onResolved).toHaveBeenCalledWith(false));
        expect(onResolved).toHaveBeenCalledTimes(1);
    });

    // #644: Escape resuelve false
    it('Escape resuelve la promesa con false', async () => {
        const onResolved = vi.fn();
        render(<Harness options={{ title: 'Eliminar turno' }} onResolved={onResolved} />);

        openConfirm();
        await act(async () => {
            await new Promise((resolve) => setTimeout(resolve, 0));
        });
        fireEvent.keyDown(document, { key: 'Escape' });

        await waitFor(() => expect(onResolved).toHaveBeenCalledWith(false));
        expect(onResolved).toHaveBeenCalledTimes(1);
    });

    // #644: el dialogo se cierra tras responder
    it('tras responder, el dialogo desaparece', async () => {
        render(<Harness options={{ title: 'Eliminar turno' }} onResolved={vi.fn()} />);

        openConfirm();
        fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }));

        await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    });

    // #644: variant alert, centrado tambien en 390px y sin handle
    it('en 390px el dialogo de confirmacion se centra y no muestra handle de hoja', () => {
        render(<Harness options={{ title: 'Eliminar turno' }} onResolved={vi.fn()} />);

        openConfirm();

        const dialog = screen.getByRole('dialog', { name: 'Eliminar turno' });
        expect(dialog).toHaveClass('left-[50%]', 'top-[50%]');
        expect(dialog.className).not.toContain('slide-in-from-bottom');
        expect(screen.queryByTestId('dialog-handle')).toBeNull();
    });

    // #644: tras cancelar, una nueva confirmacion vuelve a resolver
    it('una segunda confirmacion tras cancelar resuelve de nuevo', async () => {
        const onResolved = vi.fn();
        render(<Harness options={{ title: 'Eliminar turno' }} onResolved={onResolved} />);

        openConfirm();
        fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }));
        await waitFor(() => expect(onResolved).toHaveBeenLastCalledWith(false));

        openConfirm();
        fireEvent.click(screen.getByRole('button', { name: 'Eliminar' }));

        await waitFor(() => expect(onResolved).toHaveBeenLastCalledWith(true));
        expect(onResolved).toHaveBeenCalledTimes(2);
    });
});
