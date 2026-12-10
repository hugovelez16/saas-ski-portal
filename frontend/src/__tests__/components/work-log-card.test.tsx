import React from 'react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { WorkLogCard } from '@/components/work-log/work-log-card';
import { formatCurrency } from '@/lib/utils';
import type { WorkLog } from '@/lib/types';

// formatCurrency usa U+00A0 antes del euro; Testing Library normaliza el DOM a espacio normal.
const money = (n: number) => formatCurrency(n).replace(/ /g, ' ');

// Issue #302: tarjeta de turno del dashboard movil (variantes gestionada y autonoma).

afterEach(cleanup);

const NOW = new Date(2026, 11, 9, 10, 0); // turno 09:00-11:00 del 9 dic: en curso

const makeLog = (over: Partial<WorkLog> = {}): WorkLog =>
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
        netAmount: 45.5,
        grossAmount: 60,
        extraData: { datos: {}, opciones: {} },
        description: 'Grupo infantil',
        createdAt: '',
        updatedAt: '',
        ...over,
    }) as WorkLog;

const renderCard = (props: Partial<React.ComponentProps<typeof WorkLogCard>> = {}) => {
    const log = props.log ?? makeLog();
    const onSelect = vi.fn();
    const utils = render(
        <WorkLogCard
            log={log}
            variant="managed"
            leading="time"
            typeLabel="Clase particular"
            now={NOW}
            onSelect={onSelect}
            {...props}
        />,
    );
    return { ...utils, log, onSelect };
};

const expectChipColor = (text: string, colorClass: string) => {
    const chip = screen.getByText(text).closest(`[class*="${colorClass}"]`);
    expect(chip).not.toBeNull();
};

describe('WorkLogCard', () => {
    // Issue #302, contrato WorkLogCard: es un boton de al menos 64px de alto que notifica el turno al pulsarlo.
    it('es un boton con min-h-[64px] que llama a onSelect con el turno', () => {
        const { log, onSelect } = renderCard();
        const button = screen.getByRole('button');
        expect(button).toHaveAttribute('type', 'button');
        expect(button).toHaveClass('min-h-[64px]');
        fireEvent.click(button);
        expect(onSelect).toHaveBeenCalledTimes(1);
        expect(onSelect).toHaveBeenCalledWith(log);
    });

    // Issue #302, contrato WorkLogCard: leading 'time' muestra hora de inicio y de fin a la izquierda.
    it('con leading time muestra startTime y endTime', () => {
        renderCard({ leading: 'time' });
        expect(screen.getByText('09:00')).toBeInTheDocument();
        expect(screen.getByText('11:00')).toBeInTheDocument();
    });

    // Issue #302, contrato WorkLogCard: la API devuelve horas con segundos; se muestran como HH:mm.
    it('con leading time recorta las horas "09:00:00" a "09:00"', () => {
        renderCard({ leading: 'time', log: makeLog({ startTime: '09:00:00', endTime: '11:00:00' }) });
        expect(screen.getByText('09:00')).toBeInTheDocument();
        expect(screen.getByText('11:00')).toBeInTheDocument();
        expect(screen.queryByText('09:00:00')).toBeNull();
    });

    // Issue #302, contrato WorkLogCard: leading 'date' muestra el dia con dos digitos y el mes abreviado en espanol.
    it('con leading date muestra dia con 2 digitos y mes abreviado', () => {
        renderCard({ leading: 'date' });
        expect(screen.getByText('09')).toBeInTheDocument();
        expect(screen.getByText(/^dic/)).toBeInTheDocument();
    });

    // Issue #302, contrato WorkLogCard: titulo = typeLabel; subtitulo = description.
    it('muestra typeLabel como titulo y description como subtitulo', () => {
        renderCard({ typeLabel: 'Clase particular' });
        expect(screen.getByText('Clase particular')).toBeInTheDocument();
        expect(screen.getByText('Grupo infantil')).toBeInTheDocument();
    });

    // Issue #302, contrato WorkLogCard: la duracion en horas no se muestra en la tarjeta con leading 'time'.
    it('no muestra la duracion en horas con leading time', () => {
        const { container } = renderCard({ leading: 'time' });
        expect(container.textContent).not.toMatch(/\b2\s?h\b/);
    });

    describe('variante managed', () => {
        // Issue #302, contrato WorkLogCard: en gestionada solo hay chip de estado; nunca importes.
        // Issue #317, identidad visual: chips En curso / Programado / Hecho, sin indigo
        it('en curso muestra chip En curso en verde', () => {
            renderCard({ variant: 'managed', now: NOW });
            expect(screen.getByText('En curso')).toBeInTheDocument();
            expectChipColor('En curso', 'bg-emerald-100');
        });

        it('futuro muestra chip Programado en slate', () => {
            renderCard({ variant: 'managed', now: new Date(2026, 11, 9, 8, 0) });
            expect(screen.getByText('Programado')).toBeInTheDocument();
            expectChipColor('Programado', 'bg-slate-100');
        });

        it('pasado muestra chip Hecho en verde', () => {
            renderCard({ variant: 'managed', now: new Date(2026, 11, 9, 12, 0) });
            expect(screen.getByText('Hecho')).toBeInTheDocument();
            expectChipColor('Hecho', 'bg-emerald-100');
        });

        it('no muestra los textos Cobrado, Pendiente, Programada ni Hecha', () => {
            // Issue #317: los estados se nombran En curso / Programado / Hecho en ambas variantes
            renderCard({ variant: 'managed', now: NOW });
            ['Cobrado', 'Pendiente', 'Programada', 'Hecha'].forEach((t) => expect(screen.queryByText(t)).toBeNull());
        });

        it('ninguna clase de la tarjeta contiene indigo', () => {
            // Issue #317, identidad visual: la tarjeta de turno no usa la paleta indigo
            const { container } = renderCard({ variant: 'managed', now: new Date(2026, 11, 9, 8, 0) });
            const classes = Array.from(container.querySelectorAll('[class]')).map((el) => el.getAttribute('class') ?? '');
            classes.forEach((cls) => expect(cls).not.toContain('indigo'));
        });

        it('no muestra importes ni simbolo de euro', () => {
            const { container } = renderCard({ variant: 'managed', now: NOW });
            expect(container.textContent).not.toContain('€');
            expect(screen.queryByText(money(45.5))).toBeNull();
            expect(screen.queryByText(money(60))).toBeNull();
        });
    });

    describe('variante autonomous', () => {
        // Issue #302, contrato WorkLogCard: en autonoma muestra el importe con formatCurrency y chip de cobro.
        it('turno hecho muestra importe y chip Hecho en verde', () => {
            renderCard({ variant: 'autonomous', now: new Date(2026, 11, 9, 12, 0) });
            expect(screen.getByText(money(45.5))).toBeInTheDocument();
            expect(screen.getByText('Hecho')).toBeInTheDocument();
            expectChipColor('Hecho', 'bg-emerald-100');
        });

        it('turno en curso muestra importe y chip En curso en verde', () => {
            renderCard({ variant: 'autonomous', now: NOW });
            expect(screen.getByText(money(45.5))).toBeInTheDocument();
            expect(screen.getByText('En curso')).toBeInTheDocument();
            expectChipColor('En curso', 'bg-emerald-100');
        });

        it('turno futuro muestra chip Programado en slate', () => {
            renderCard({ variant: 'autonomous', now: new Date(2026, 11, 9, 8, 0) });
            expect(screen.getByText('Programado')).toBeInTheDocument();
            expectChipColor('Programado', 'bg-slate-100');
        });

        it('no muestra los textos Cobrado, Pendiente, Programada ni Hecha', () => {
            // Issue #317: sin estados de cobro en la variante autonoma
            renderCard({ variant: 'autonomous', now: NOW });
            ['Cobrado', 'Pendiente', 'Programada', 'Hecha'].forEach((t) => expect(screen.queryByText(t)).toBeNull());
        });

        it('ninguna clase de la tarjeta autonoma contiene indigo', () => {
            // Issue #317, identidad visual
            const { container } = renderCard({ variant: 'autonomous', now: new Date(2026, 11, 9, 8, 0) });
            const classes = Array.from(container.querySelectorAll('[class]')).map((el) => el.getAttribute('class') ?? '');
            classes.forEach((cls) => expect(cls).not.toContain('indigo'));
        });

        it('la variante autonoma sigue mostrando el importe', () => {
            // Issue #317: el importe se mantiene en autonoma aunque cambien los chips
            renderCard({ variant: 'autonomous', now: NOW });
            expect(screen.getByText(money(45.5))).toBeInTheDocument();
        });
    });
});
