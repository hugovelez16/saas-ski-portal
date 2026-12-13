import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, act, cleanup } from '@testing-library/react';
import { Sheet, SheetContent, SheetHeader, SheetTitle } from '@/components/ui/sheet';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { WorkLogDetailSheet } from '@/components/work-log/work-log-detail-sheet';
import { usePermissions } from '@/hooks/use-permissions';
import { isEditableField, scrollFocusedFieldIntoView } from '@/hooks/use-visual-viewport';
import type { Company, WorkLog } from '@/lib/types';

vi.mock('@/hooks/use-permissions', () => ({
    usePermissions: vi.fn(),
}));

type ViewportListener = (event?: unknown) => void;

interface FakeVisualViewport {
    height: number;
    offsetTop: number;
    addEventListener: ReturnType<typeof vi.fn>;
    removeEventListener: ReturnType<typeof vi.fn>;
    emit: (type: 'resize' | 'scroll') => void;
}

const createFakeVisualViewport = (height: number, offsetTop = 0): FakeVisualViewport => {
    const listeners = new Map<string, Set<ViewportListener>>();
    return {
        height,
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
};

const company = {
    id: 'c-1',
    name: 'Escuela Test',
    taxConfig: {},
    worklogDefinitions: {
        particular: {
            label: 'Clase particular',
            unit: 'hours',
            fields: ['alumno'],
            options: [],
        },
    },
    createdAt: '',
    updatedAt: '',
} as unknown as Company;

const makeLog = (): WorkLog =>
    ({
        id: crypto.randomUUID(),
        userId: 'u-1',
        companyId: 'c-1',
        type: 'particular',
        startDate: '2026-12-09',
        endDate: '2026-12-09',
        startTime: '09:00',
        endTime: '11:00',
        durationHours: 2,
        netAmount: 45,
        grossAmount: 60,
        extraData: { datos: { alumno: 'Ana' }, opciones: {} },
        description: 'Detalle',
        createdAt: '',
        updatedAt: '',
    }) as WorkLog;

describe('SheetContent, WorkLogDetailSheet y DialogContent con teclado virtual (#337)', () => {
    const originalVisualViewport = window.visualViewport;
    const originalInnerHeight = window.innerHeight;
    let vv: FakeVisualViewport;
    let scrollToSpy: ReturnType<typeof vi.spyOn>;

    beforeEach(() => {
        vi.mocked(usePermissions).mockReturnValue({
            isManaged: false,
            role: 'worker',
            canEditWorkLog: vi.fn(() => true),
        } as unknown as ReturnType<typeof usePermissions>);

        Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: 800 });
        vv = createFakeVisualViewport(800, 0);
        Object.defineProperty(window, 'visualViewport', { configurable: true, writable: true, value: vv });
        scrollToSpy = vi.spyOn(window, 'scrollTo').mockImplementation(() => {});
    });

    afterEach(() => {
        cleanup();
        scrollToSpy.mockRestore();
        Object.defineProperty(window, 'visualViewport', {
            configurable: true,
            writable: true,
            value: originalVisualViewport,
        });
        Object.defineProperty(window, 'innerHeight', {
            configurable: true,
            writable: true,
            value: originalInnerHeight,
        });
    });

    it('SheetContent side="bottom" sin visualViewport usa respaldo dvh y scroll interno contenido', () => {
        Object.defineProperty(window, 'visualViewport', {
            configurable: true,
            writable: true,
            value: undefined,
        });

        render(
            <Sheet open onOpenChange={vi.fn()}>
                <SheetContent side="bottom">
                    <SheetHeader>
                        <SheetTitle>Hoja</SheetTitle>
                    </SheetHeader>
                </SheetContent>
            </Sheet>,
        );

        const dialog = screen.getByRole('dialog');
        expect(dialog).toHaveClass('max-h-[calc(100dvh-2rem)]', 'overflow-y-auto', 'overscroll-contain');
    });

    it('SheetContent side="bottom" con teclado abierto ajusta maxHeight/bottom, evita scroll de fondo y enfoca el campo', () => {
        render(
            <Sheet open onOpenChange={vi.fn()}>
                <SheetContent side="bottom">
                    <SheetHeader>
                        <SheetTitle>Hoja con campo</SheetTitle>
                    </SheetHeader>
                    <input aria-label="Campo hoja" />
                </SheetContent>
            </Sheet>,
        );

        const input = screen.getByRole('textbox', { name: 'Campo hoja' });
        const scrollIntoViewMock = vi.fn();
        input.scrollIntoView = scrollIntoViewMock;

        act(() => {
            input.focus();
            vv.height = 450;
            vv.offsetTop = 30;
            vv.emit('resize');
        });

        const dialog = screen.getByRole('dialog');
        expect(dialog.style.maxHeight).toBe('418px');
        expect(dialog.style.bottom).toBe('320px');
        expect(scrollToSpy).toHaveBeenCalledWith(0, 0);
        expect(scrollIntoViewMock).toHaveBeenCalledWith({ block: 'nearest' });
    });

    it('WorkLogDetailSheet usa respaldo dvh y reacciona al viewport visual con teclado abierto', () => {
        render(<WorkLogDetailSheet log={makeLog()} open onOpenChange={vi.fn()} company={company} />);

        const dialog = screen.getByRole('dialog');
        expect(dialog.className).not.toContain('max-h-[90vh]');
        expect(dialog).toHaveClass('max-h-[calc(100dvh-2rem)]', 'overflow-y-auto', 'overscroll-contain');

        act(() => {
            vv.height = 450;
            vv.offsetTop = 30;
            vv.emit('resize');
        });

        expect(dialog.style.maxHeight).toBe('418px');
        expect(dialog.style.bottom).toBe('320px');
    });

    it('DialogContent con teclado abierto contiene overscroll, evita scroll de fondo y enfoca el campo', () => {
        render(
            <Dialog open onOpenChange={vi.fn()}>
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>Dialogo</DialogTitle>
                    </DialogHeader>
                    <input aria-label="Campo dialogo" />
                </DialogContent>
            </Dialog>,
        );

        const dialog = screen.getByRole('dialog');
        expect(dialog).toHaveClass('overscroll-contain');

        const input = screen.getByRole('textbox', { name: 'Campo dialogo' });
        const scrollIntoViewMock = vi.fn();
        input.scrollIntoView = scrollIntoViewMock;

        act(() => {
            input.focus();
            vv.height = 450;
            vv.offsetTop = 30;
            vv.emit('resize');
        });

        expect(scrollToSpy).toHaveBeenCalledWith(0, 0);
        expect(scrollIntoViewMock).toHaveBeenCalledWith({ block: 'nearest' });
    });

    it('con visualViewport presente y teclado cerrado no inyecta style inline ni desplaza al enfocar', () => {
        render(
            <Sheet open onOpenChange={vi.fn()}>
                <SheetContent side="bottom" className="max-h-[85vh]">
                    <SheetHeader>
                        <SheetTitle>Hoja cerrada</SheetTitle>
                    </SheetHeader>
                    <input aria-label="Campo hoja cerrado" />
                </SheetContent>
            </Sheet>,
        );

        const sheetDialog = screen.getByRole('dialog');
        expect(sheetDialog.style.maxHeight).toBe('');
        expect(sheetDialog.style.bottom).toBe('');

        const sheetInput = screen.getByRole('textbox', { name: 'Campo hoja cerrado' });
        const sheetScrollMock = vi.fn();
        sheetInput.scrollIntoView = sheetScrollMock;
        act(() => {
            sheetInput.focus();
        });
        expect(sheetScrollMock).not.toHaveBeenCalled();

        cleanup();

        render(
            <Dialog open onOpenChange={vi.fn()}>
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>Dialogo cerrado</DialogTitle>
                    </DialogHeader>
                    <input aria-label="Campo dialogo cerrado" />
                </DialogContent>
            </Dialog>,
        );

        const modalDialog = screen.getByRole('dialog');
        expect(modalDialog.style.maxHeight).toBe('');
        expect(modalDialog.style.top).toBe('');

        const modalInput = screen.getByRole('textbox', { name: 'Campo dialogo cerrado' });
        const modalScrollMock = vi.fn();
        modalInput.scrollIntoView = modalScrollMock;
        act(() => {
            modalInput.focus();
        });
        expect(modalScrollMock).not.toHaveBeenCalled();
    });

    it('con teclado abierto, cambiar el foco a otro campo dispara scrollIntoView via onFocusCapture', () => {
        render(
            <Sheet open onOpenChange={vi.fn()}>
                <SheetContent side="bottom">
                    <SheetHeader>
                        <SheetTitle>Hoja multi campo</SheetTitle>
                    </SheetHeader>
                    <input aria-label="Hoja campo 1" />
                    <input aria-label="Hoja campo 2" />
                </SheetContent>
            </Sheet>,
        );

        act(() => {
            vv.height = 450;
            vv.offsetTop = 20;
            vv.emit('resize');
        });

        const sheetSecond = screen.getByRole('textbox', { name: 'Hoja campo 2' });
        const sheetScrollMock = vi.fn();
        sheetSecond.scrollIntoView = sheetScrollMock;
        act(() => {
            sheetSecond.focus();
        });
        expect(sheetScrollMock).toHaveBeenCalledWith({ block: 'nearest' });

        cleanup();

        render(
            <Dialog open onOpenChange={vi.fn()}>
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>Dialogo multi campo</DialogTitle>
                    </DialogHeader>
                    <input aria-label="Dialogo campo 1" />
                    <input aria-label="Dialogo campo 2" />
                </DialogContent>
            </Dialog>,
        );

        act(() => {
            vv.height = 450;
            vv.offsetTop = 20;
            vv.emit('resize');
        });

        const modalSecond = screen.getByRole('textbox', { name: 'Dialogo campo 2' });
        const modalScrollMock = vi.fn();
        modalSecond.scrollIntoView = modalScrollMock;
        act(() => {
            modalSecond.focus();
        });
        expect(modalScrollMock).toHaveBeenCalledWith({ block: 'nearest' });
    });
});

describe('isEditableField y scrollFocusedFieldIntoView (#337)', () => {
    afterEach(() => {
        document.body.innerHTML = '';
    });

    it('isEditableField reconoce input, textarea, select y contentEditable', () => {
        const input = document.createElement('input');
        const textarea = document.createElement('textarea');
        const select = document.createElement('select');
        const editable = document.createElement('div');
        Object.defineProperty(editable, 'isContentEditable', { configurable: true, value: true });

        expect(isEditableField(input)).toBe(true);
        expect(isEditableField(textarea)).toBe(true);
        expect(isEditableField(select)).toBe(true);
        expect(isEditableField(editable)).toBe(true);
    });

    it('isEditableField rechaza button, div normal, null y EventTarget generico', () => {
        const button = document.createElement('button');
        const div = document.createElement('div');

        expect(isEditableField(button)).toBe(false);
        expect(isEditableField(div)).toBe(false);
        expect(isEditableField(null)).toBe(false);
        expect(isEditableField(new EventTarget())).toBe(false);
    });

    it('scrollFocusedFieldIntoView desplaza campos dentro del contenedor y respeta activeElement', () => {
        const container = document.createElement('div');
        const textarea = document.createElement('textarea');
        const select = document.createElement('select');
        const button = document.createElement('button');
        const outsideInput = document.createElement('input');

        container.append(textarea, select, button);
        document.body.append(container, outsideInput);

        const textareaScroll = vi.fn();
        const selectScroll = vi.fn();
        const buttonScroll = vi.fn();
        const outsideScroll = vi.fn();
        textarea.scrollIntoView = textareaScroll;
        select.scrollIntoView = selectScroll;
        button.scrollIntoView = buttonScroll;
        outsideInput.scrollIntoView = outsideScroll;

        scrollFocusedFieldIntoView(container, textarea);
        expect(textareaScroll).toHaveBeenCalledWith({ block: 'nearest' });

        select.focus();
        scrollFocusedFieldIntoView(container);
        expect(selectScroll).toHaveBeenCalledWith({ block: 'nearest' });

        scrollFocusedFieldIntoView(null, textarea);
        scrollFocusedFieldIntoView(container, button);
        scrollFocusedFieldIntoView(container, outsideInput);

        expect(textareaScroll).toHaveBeenCalledTimes(1);
        expect(buttonScroll).not.toHaveBeenCalled();
        expect(outsideScroll).not.toHaveBeenCalled();
    });
});

describe('DialogContent animacion centrada (#360)', () => {
    const originalVisualViewport = window.visualViewport;
    const originalInnerHeight = window.innerHeight;
    let vv: FakeVisualViewport;

    beforeEach(() => {
        Object.defineProperty(window, 'innerHeight', { configurable: true, writable: true, value: 800 });
        vv = createFakeVisualViewport(800, 0);
        Object.defineProperty(window, 'visualViewport', { configurable: true, writable: true, value: vv });
    });

    afterEach(() => {
        cleanup();
        Object.defineProperty(window, 'visualViewport', {
            configurable: true,
            writable: true,
            value: originalVisualViewport,
        });
        Object.defineProperty(window, 'innerHeight', {
            configurable: true,
            writable: true,
            value: originalInnerHeight,
        });
    });

    it('animation="centered" usa fundido y zoom sin slide-in-from-left y mantiene el manejo del teclado virtual', () => {
        render(
            <Dialog open onOpenChange={vi.fn()}>
                <DialogContent animation="centered">
                    <DialogHeader>
                        <DialogTitle>Alta centrada</DialogTitle>
                    </DialogHeader>
                    <input aria-label="Campo centrado" />
                </DialogContent>
            </Dialog>,
        );

        const dialog = screen.getByRole('dialog');
        expect(dialog.className).not.toContain('slide-in-from-left');
        expect(dialog.className).not.toContain('slide-out-to-left');
        expect(dialog).toHaveClass('data-[state=open]:zoom-in-95', 'data-[state=open]:fade-in-0', 'overscroll-contain');

        act(() => {
            vv.height = 450;
            vv.offsetTop = 20;
            vv.emit('resize');
        });

        expect(dialog.style.maxHeight).toBe('418px');
        expect(dialog.style.top).toBe('245px');
    });

    it('animation por defecto conserva la animacion estandar para el resto de dialogos', () => {
        render(
            <Dialog open onOpenChange={vi.fn()}>
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>Dialogo estandar</DialogTitle>
                    </DialogHeader>
                </DialogContent>
            </Dialog>,
        );

        const dialog = screen.getByRole('dialog');
        expect(dialog.className).toContain('slide-in-from-left-1/2');
    });
});
