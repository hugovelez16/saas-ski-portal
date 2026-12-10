// Issue #336: limites de eventos por celda (mes y semana), lista con monitor, tipo e importe, y opciones por vista.
// jsdom no calcula layout: el limite por celda en mes se comprueba sobre el DOM que FullCalendar genera con
// dayMaxEvents numerico (limite por conteo, no por alto). Las opciones de semana se comprueban sobre las props
// que recibe FullCalendar, interceptadas con un envoltorio que delega en el componente real.
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import type { ComponentType } from 'react';
import { render, screen, cleanup } from '@testing-library/react';
import { WorkLogCalendarInner } from '../work-log-calendar';
import { workLogToEvent, type CalendarLog } from '../work-log-events';
import { formatCurrency } from '@/lib/utils';

const calendarSpy = vi.hoisted(() => ({
    props: [] as Array<Record<string, unknown>>,
}));

vi.mock('@fullcalendar/react', async (importOriginal) => {
    const React = await import('react');
    const mod = await importOriginal<typeof import('@fullcalendar/react')>();
    const Actual = mod.default as unknown as ComponentType<Record<string, unknown>>;
    const Spy = React.forwardRef<unknown, Record<string, unknown>>((props, ref) => {
        calendarSpy.props.push(props);
        return React.createElement(Actual, { ...props, ref });
    });
    Spy.displayName = 'FullCalendarSpy';
    return { ...mod, default: Spy };
});

type LogWithAmounts = CalendarLog & { netAmount?: number | null; grossAmount?: number | null };

const pad = (n: number) => String(n).padStart(2, '0');
const todayLocal = (): string => {
    const now = new Date();
    return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
};

const makeLog = (id: string, over: Partial<LogWithAmounts> = {}): LogWithAmounts => ({
    id,
    userId: 'user-1',
    companyId: 'company-1',
    type: 'Turno',
    date: todayLocal(),
    startDate: null,
    endDate: null,
    startTime: null,
    endTime: null,
    description: `Jornada ${id}`,
    notes: null,
    ...over,
});

/** Ultima llamada recibida por el FullCalendar real renderizado. */
const lastCalendarProps = (): Record<string, unknown> => {
    const last = calendarSpy.props.at(-1);
    if (!last) throw new Error('FullCalendar no se ha renderizado');
    return last;
};

/** Lee una opcion de FullCalendar, tanto si va como prop de primer nivel como dentro de views[view]. */
const optionFor = (view: string, key: string): unknown => {
    const props = lastCalendarProps();
    if (key in props) return props[key];
    const viewsOpts = props.views as Record<string, Record<string, unknown>> | undefined;
    return viewsOpts?.[view]?.[key];
};

beforeEach(() => {
    calendarSpy.props.length = 0;
});

afterEach(() => {
    cleanup();
});

describe('WorkLogCalendarInner: vista mensual (#336)', () => {
    // #336 criterio 2: maximo 3 eventos visibles por celda en dayGridMonth
    it('muestra 3 eventos por celda y un enlace +2 mas cuando hay 5 eventos el mismo dia', () => {
        const events = Array.from({ length: 5 }, (_, i) =>
            workLogToEvent(makeLog(`log-${i + 1}`)),
        );

        const { container } = render(
            <WorkLogCalendarInner events={events} initialView="dayGridMonth" mobile={false} />,
        );

        // FullCalendar deja en el DOM los eventos que no caben, con visibility hidden en su harness.
        const visibleEvents = Array.from(container.querySelectorAll('.fc-event')).filter(
            (el) => el.closest<HTMLElement>('.fc-daygrid-event-harness')?.style.visibility !== 'hidden',
        );
        expect(visibleEvents).toHaveLength(3);
        const moreLink = container.querySelector('.fc-more-link');
        expect(moreLink).not.toBeNull();
        expect(moreLink).toHaveTextContent('+2 más');
    });

    // #336 criterio 2: el limite de la vista mensual se pasa a FullCalendar como dayMaxEvents = 3
    it('pasa dayMaxEvents = 3 a FullCalendar en la vista mensual', () => {
        render(<WorkLogCalendarInner events={[]} initialView="dayGridMonth" mobile={false} />);

        expect(lastCalendarProps().dayMaxEvents).toBe(3);
    });
});

describe('WorkLogCalendarInner: vista semanal (#336)', () => {
    // #336 criterio 2: en timeGridWeek el apilado maximo es 4 y los eventos no se solapan en horizontal
    it('pasa eventMaxStack = 4 y slotEventOverlap = false en timeGridWeek', () => {
        render(<WorkLogCalendarInner events={[]} initialView="timeGridWeek" mobile={false} />);

        expect(optionFor('timeGridWeek', 'eventMaxStack')).toBe(4);
        expect(optionFor('timeGridWeek', 'slotEventOverlap')).toBe(false);
    });

    // R-TUR-23: los solapes de un mismo monitor estan permitidos y no se ocultan
    it('muestra todos los eventos solapados del mismo dia y horario cuando hay 4 o menos', () => {
        const monitors = ['Ana G.', 'Luis P.', 'Marta R.', 'Iker S.'];
        const events = monitors.map((name, i) =>
            workLogToEvent(
                makeLog(`solape-${i + 1}`, { startTime: '10:00', endTime: '14:00', description: `Turno ${name}` }),
                { monitorName: name },
            ),
        );

        const { container } = render(
            <WorkLogCalendarInner events={events} initialView="timeGridWeek" mobile={false} />,
        );

        // jsdom no calcula layout: FullCalendar marca visibility hidden en los harness sin coordenadas,
        // asi que la visibilidad real se infiere de que no haya enlace "+N mas" (que oculta los eventos sobrantes).
        const renderedEvents = Array.from(container.querySelectorAll('.fc-event'));
        expect(renderedEvents).toHaveLength(monitors.length);
        expect(container.querySelector('.fc-timegrid-more-link, .fc-more-link')).toBeNull();
        for (const name of monitors) {
            expect(screen.getByText(`Turno ${name}`)).toBeInTheDocument();
        }
    });
});

describe('WorkLogCalendarInner: vista diaria (#336)', () => {
    // #336: las opciones de apilado de semana no se aplican a timeGridDay
    it('no recibe eventMaxStack ni slotEventOverlap = false en timeGridDay', () => {
        render(<WorkLogCalendarInner events={[]} initialView="timeGridDay" mobile={false} />);

        const props = lastCalendarProps();
        expect('eventMaxStack' in props).toBe(false);
        expect('slotEventOverlap' in props).toBe(false);
        expect(optionFor('timeGridDay', 'eventMaxStack')).toBeUndefined();
        expect(optionFor('timeGridDay', 'slotEventOverlap')).not.toBe(false);
    });
});

describe('WorkLogCalendarInner: vista lista (#336)', () => {
    // #336 criterio 2: cada fila muestra el monitor y el tipo del registro
    it('muestra el nombre del monitor y el tipo en cada fila de la lista', () => {
        const event = workLogToEvent(
            makeLog('log-a', { type: 'Turno', description: 'Clase de esqui' }),
            { monitorName: 'Ana G.' },
        );

        render(<WorkLogCalendarInner events={[event]} initialView="listWeek" mobile={false} />);

        expect(screen.getByText('Ana G.')).toBeInTheDocument();
        expect(screen.getByText('Turno')).toBeInTheDocument();
    });

    // #336 criterio 2: con showAmounts se muestra el importe neto formateado
    it('muestra el importe formateado con showAmounts cuando el log trae netAmount', () => {
        const event = workLogToEvent(
            makeLog('log-a', { netAmount: 100.5, grossAmount: 121.6 }),
            { monitorName: 'Ana G.' },
        );

        render(
            <WorkLogCalendarInner
                events={[event]}
                initialView="listWeek"
                mobile={false}
                showAmounts
            />,
        );

        // formatCurrency usa espacio no separable (U+00A0); el DOM normaliza los espacios, así que el texto buscado también.
        expect(screen.getByText(formatCurrency(100.5).replace(/\s/g, ' '))).toBeInTheDocument();
        expect(screen.queryByText(formatCurrency(121.6))).toBeNull();
    });

    // #336 criterio 2: sin showAmounts no se muestra ningun importe, aunque el log lo traiga
    it('no muestra el importe sin showAmounts aunque el log traiga netAmount', () => {
        const event = workLogToEvent(
            makeLog('log-a', { netAmount: 100.5, grossAmount: 121.6 }),
            { monitorName: 'Ana G.' },
        );

        render(<WorkLogCalendarInner events={[event]} initialView="listWeek" mobile={false} />);

        expect(screen.queryByText(formatCurrency(100.5))).toBeNull();
        expect(screen.queryByText(formatCurrency(121.6))).toBeNull();
    });

    // #336 criterio 2: con showAmounts y sin importe numerico en el log, la fila no muestra importe
    it('no muestra importe con showAmounts cuando el log no trae importe numerico', () => {
        const event = workLogToEvent(makeLog('log-a', { netAmount: null, grossAmount: null }), {
            monitorName: 'Ana G.',
        });

        render(
            <WorkLogCalendarInner
                events={[event]}
                initialView="listWeek"
                mobile={false}
                showAmounts
            />,
        );

        expect(screen.getByText('Ana G.')).toBeInTheDocument();
        expect(screen.queryByText(formatCurrency(0))).toBeNull();
        expect(document.body.textContent).not.toContain('€');
    });
});
