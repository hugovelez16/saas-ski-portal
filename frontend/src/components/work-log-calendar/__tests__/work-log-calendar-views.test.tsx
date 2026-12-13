// Issue #336: limites de eventos por celda (mes y semana), lista con monitor, tipo e importe, y opciones por vista.
// jsdom no calcula layout: el limite por celda en mes se comprueba sobre el DOM que FullCalendar genera con
// dayMaxEvents numerico (limite por conteo, no por alto). Las opciones de semana se comprueban sobre las props
// que recibe FullCalendar, interceptadas con un envoltorio que delega en el componente real.
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import type { ComponentType } from 'react';
import { render, screen, cleanup, fireEvent, within } from '@testing-library/react';
import { WorkLogCalendarInner } from '../work-log-calendar';
import { workLogToEvent, type CalendarLog } from '../work-log-events';
import { CALENDAR_HOURS_KEY, CALENDAR_VIEW_KEY_PREFIX } from '@/lib/calendar-preferences';
import { formatCurrency } from '@/lib/utils';

// jsdom no implementa ResizeObserver, usado por Popover de Radix.
class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
}
vi.stubGlobal('ResizeObserver', ResizeObserverStub);

const calendarSpy = vi.hoisted(() => ({
    props: [] as Array<Record<string, unknown>>,
    instance: null as { getApi: () => { gotoDate: (d: Date) => void } } | null,
}));

vi.mock('@fullcalendar/react', async (importOriginal) => {
    const React = await import('react');
    const mod = await importOriginal<typeof import('@fullcalendar/react')>();
    const Actual = mod.default as unknown as ComponentType<Record<string, unknown>>;
    const Spy = React.forwardRef<unknown, Record<string, unknown>>((props, ref) => {
        calendarSpy.props.push(props);
        const mergedRef = (node: unknown) => {
            calendarSpy.instance = node as { getApi: () => { gotoDate: (d: Date) => void } } | null;
            if (typeof ref === 'function') {
                ref(node);
            } else if (ref && typeof ref === 'object') {
                (ref as { current: unknown }).current = node;
            }
        };
        return React.createElement(Actual, { ...props, ref: mergedRef });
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
    calendarSpy.instance = null;
    localStorage.clear();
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

describe('WorkLogCalendarInner: botones de vista (#431)', () => {
    // #431 criterio 1: showViewButtons=false elimina los botones de vista de la cabecera (escritorio)
    it('con showViewButtons=false no incluye ningun boton de vista en la cabecera de escritorio', () => {
        render(
            <WorkLogCalendarInner
                events={[]}
                initialView="timeGridWeek"
                mobile={false}
                showViewButtons={false}
            />,
        );

        const headerToolbar = lastCalendarProps().headerToolbar as { left?: string; right?: string };
        expect(headerToolbar.left).toBe('prev,next today');
        expect(headerToolbar.right).toBe('');
        expect(screen.queryByRole('button', { name: 'Mes' })).toBeNull();
        expect(screen.queryByRole('button', { name: 'Semana' })).toBeNull();
        expect(screen.queryByRole('button', { name: 'Lista' })).toBeNull();
        expect(screen.queryByRole('button', { name: 'Día' })).toBeNull();
    });

    // #431 criterio 1: con showViewButtons=false tambien en movil la cabecera no lleva vistas
    it('con showViewButtons=false no incluye vistas en la cabecera movil', () => {
        render(
            <WorkLogCalendarInner
                events={[]}
                initialView="listWeek"
                mobile={true}
                showViewButtons={false}
            />,
        );

        const headerToolbar = lastCalendarProps().headerToolbar as { left?: string; right?: string };
        expect(headerToolbar.left).toBe('prev,next today');
        expect(headerToolbar.right).toBe('');
    });

    // #431 criterio 1: por defecto (sin prop) los botones de vista siguen visibles
    it('sin showViewButtons muestra los botones de vista en la cabecera de escritorio', () => {
        render(<WorkLogCalendarInner events={[]} initialView="timeGridWeek" mobile={false} />);

        const headerToolbar = lastCalendarProps().headerToolbar as { right?: string };
        expect(headerToolbar.right).toContain('dayGridMonth');
        expect(screen.getByRole('button', { name: 'Mes' })).toBeInTheDocument();
    });
});

describe('WorkLogCalendarInner: vista lista mensual (#431)', () => {
    // #431 criterio 2: initialView="listMonth" renderiza la vista de lista mensual de FullCalendar
    it('renderiza .fc-listMonth-view cuando initialView es listMonth', () => {
        const { container } = render(
            <WorkLogCalendarInner
                events={[]}
                initialView="listMonth"
                views={['dayGridMonth', 'timeGridWeek', 'listMonth']}
                mobile={false}
            />,
        );

        expect(container.querySelector('.fc-listMonth-view')).not.toBeNull();
    });

    // #431 criterio 2: las filas de listMonth muestran monitor y tipo como listWeek
    it('muestra el nombre del monitor y el tipo en cada fila de listMonth', () => {
        const event = workLogToEvent(
            makeLog('log-m', { type: 'Turno', description: 'Clase de esqui' }),
            { monitorName: 'Ana G.' },
        );

        render(
            <WorkLogCalendarInner
                events={[event]}
                initialView="listMonth"
                views={['dayGridMonth', 'timeGridWeek', 'listMonth']}
                mobile={false}
            />,
        );

        expect(screen.getByText('Ana G.')).toBeInTheDocument();
        expect(screen.getByText('Turno')).toBeInTheDocument();
    });

    // #431 criterio 2: con showAmounts listMonth muestra el importe neto formateado como listWeek
    it('muestra el importe formateado con showAmounts en listMonth', () => {
        const event = workLogToEvent(
            makeLog('log-m', { netAmount: 100.5, grossAmount: 121.6 }),
            { monitorName: 'Ana G.' },
        );

        render(
            <WorkLogCalendarInner
                events={[event]}
                initialView="listMonth"
                views={['dayGridMonth', 'timeGridWeek', 'listMonth']}
                mobile={false}
                showAmounts
            />,
        );

        expect(screen.getByText(formatCurrency(100.5).replace(/\s/g, ' '))).toBeInTheDocument();
        expect(screen.queryByText(formatCurrency(121.6))).toBeNull();
    });

    // #431 criterio 2: listMonth muestra eventos de distintas semanas del mes visible (dia 3 y dia 25)
    it('muestra eventos del dia 3 y del dia 25 del mismo mes en listMonth', () => {
        const now = new Date();
        const ym = `${now.getFullYear()}-${pad(now.getMonth() + 1)}`;
        const eventDay3 = workLogToEvent(
            makeLog('log-dia-3', { date: `${ym}-03`, description: 'Jornada dia tres' }),
            { monitorName: 'Ana G.' },
        );
        const eventDay25 = workLogToEvent(
            makeLog('log-dia-25', { date: `${ym}-25`, description: 'Jornada dia veinticinco' }),
            { monitorName: 'Luis P.' },
        );

        render(
            <WorkLogCalendarInner
                events={[eventDay3, eventDay25]}
                initialView="listMonth"
                views={['dayGridMonth', 'timeGridWeek', 'listMonth']}
                mobile={false}
            />,
        );

        expect(screen.getByText('Jornada dia tres')).toBeInTheDocument();
        expect(screen.getByText('Jornada dia veinticinco')).toBeInTheDocument();
    });

    // #431 criterio 2: en listMonth onRangeChange recibe el primer y el ultimo dia del mes visible
    it('llama a onRangeChange con start el dia 1 y end el ultimo dia del mes en listMonth', () => {
        const onRangeChange = vi.fn();
        const now = new Date();
        const lastDay = new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate();

        render(
            <WorkLogCalendarInner
                events={[]}
                initialView="listMonth"
                views={['dayGridMonth', 'timeGridWeek', 'listMonth']}
                mobile={false}
                onRangeChange={onRangeChange}
            />,
        );

        const lastRange = onRangeChange.mock.calls.at(-1)?.[0] as { start: Date; end: Date };
        expect(lastRange.start.getDate()).toBe(1);
        expect(lastRange.start.getMonth()).toBe(now.getMonth());
        expect(lastRange.end.getDate()).toBe(lastDay);
        expect(lastRange.end.getMonth()).toBe(now.getMonth());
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

describe('WorkLogCalendarInner: selector de fecha, rango horario y vista recordada (#362)', () => {
    it('selector de fecha abre calendario en espanol (lunes primero), llama a gotoDate y actualiza onRangeChange', async () => {
        const onRangeChange = vi.fn();
        const today = new Date();
        const targetDay = today.getDate() === 15 ? 16 : 15;

        render(
            <WorkLogCalendarInner
                events={[]}
                initialView="timeGridDay"
                mobile={false}
                onRangeChange={onRangeChange}
            />,
        );

        const api = calendarSpy.instance!.getApi();
        const gotoSpy = vi.spyOn(api, 'gotoDate');

        fireEvent.click(screen.getByRole('button', { name: /Seleccionar fecha:/i }));

        const popover = await screen.findByTestId('calendar-date-picker-popover');
        const headers = within(popover).getAllByRole('columnheader');
        expect(headers[0]).toHaveTextContent(/^lu$/i);
        expect(headers[6]).toHaveTextContent(/^do$/i);

        const dayButton = within(popover).getByRole('gridcell', { name: String(targetDay) });
        fireEvent.click(dayButton);

        expect(gotoSpy).toHaveBeenCalledTimes(1);
        const passedDate = gotoSpy.mock.calls[0][0] as Date;
        expect(passedDate.getDate()).toBe(targetDay);

        const lastRange = onRangeChange.mock.calls.at(-1)?.[0] as { start: Date; end: Date };
        expect(lastRange.start.getDate()).toBe(targetDay);
        expect(lastRange.end.getDate()).toBe(targetDay);
    });

    it('en movil tambien muestra el selector de fecha y navega con gotoDate', async () => {
        const today = new Date();
        const targetDay = today.getDate() === 15 ? 16 : 15;

        render(
            <WorkLogCalendarInner
                events={[]}
                initialView="timeGridDay"
                mobile={true}
            />,
        );

        const api = calendarSpy.instance!.getApi();
        const gotoSpy = vi.spyOn(api, 'gotoDate');

        fireEvent.click(screen.getByRole('button', { name: /Seleccionar fecha:/i }));
        const popover = await screen.findByTestId('calendar-date-picker-popover');
        fireEvent.click(within(popover).getByRole('gridcell', { name: String(targetDay) }));

        expect(gotoSpy).toHaveBeenCalledTimes(1);
    });

    it('aplica el rango horario guardado en localStorage y hace fallback ante valores corruptos', () => {
        localStorage.setItem(CALENDAR_HOURS_KEY, JSON.stringify({ start: 8, end: 18 }));
        const { unmount } = render(
            <WorkLogCalendarInner events={[]} initialView="timeGridDay" mobile={false} />,
        );
        expect(lastCalendarProps().slotMinTime).toBe('08:00:00');
        expect(lastCalendarProps().slotMaxTime).toBe('18:00:00');
        unmount();

        localStorage.setItem(CALENDAR_HOURS_KEY, '{corrupto');
        const { unmount: unmountCorrupt } = render(
            <WorkLogCalendarInner events={[]} initialView="timeGridDay" mobile={false} />,
        );
        expect(lastCalendarProps().slotMinTime).toBe('06:00:00');
        expect(lastCalendarProps().slotMaxTime).toBe('22:00:00');
        unmountCorrupt();

        localStorage.setItem(CALENDAR_HOURS_KEY, JSON.stringify({ start: 20, end: 8 }));
        render(<WorkLogCalendarInner events={[]} initialView="timeGridDay" mobile={false} />);
        expect(lastCalendarProps().slotMinTime).toBe('06:00:00');
        expect(lastCalendarProps().slotMaxTime).toBe('22:00:00');
    });

    it('permite cambiar Desde y Hasta en timeGridWeek, persiste en localStorage y se oculta en mes/lista', () => {
        render(<WorkLogCalendarInner events={[]} initialView="timeGridWeek" mobile={false} />);

        const startSelect = screen.getByLabelText('Desde') as HTMLSelectElement;
        const endSelect = screen.getByLabelText('Hasta') as HTMLSelectElement;
        fireEvent.change(startSelect, { target: { value: '9' } });
        fireEvent.change(endSelect, { target: { value: '17' } });

        expect(lastCalendarProps().slotMinTime).toBe('09:00:00');
        expect(lastCalendarProps().slotMaxTime).toBe('17:00:00');
        expect(localStorage.getItem(CALENDAR_HOURS_KEY)).toBe(JSON.stringify({ start: 9, end: 17 }));

        fireEvent.click(screen.getByRole('button', { name: 'Mes' }));
        expect(screen.queryByLabelText('Desde')).toBeNull();
        expect(screen.queryByLabelText('Hasta')).toBeNull();

        fireEvent.click(screen.getByRole('button', { name: 'Lista' }));
        expect(screen.queryByLabelText('Desde')).toBeNull();
        expect(screen.queryByLabelText('Hasta')).toBeNull();

        fireEvent.click(screen.getByRole('button', { name: 'Día' }));
        expect(screen.getByLabelText('Desde')).toBeInTheDocument();
        expect(screen.getByLabelText('Hasta')).toBeInTheDocument();
    });

    it('cuando showDatePicker es false mantiene el titulo nativo de FullCalendar en center', () => {
        render(
            <WorkLogCalendarInner
                events={[]}
                initialView="dayGridMonth"
                showDatePicker={false}
                mobile={false}
            />,
        );

        expect(screen.queryByRole('button', { name: /Seleccionar fecha:/i })).toBeNull();
        const headerToolbar = lastCalendarProps().headerToolbar as { center?: string };
        expect(headerToolbar.center).toBe('title');
    });

    it('recuerda la vista guardada por pagina, hace fallback si no esta permitida y mapea timeGridWeek a listWeek en movil', () => {
        localStorage.setItem(`${CALENDAR_VIEW_KEY_PREFIX}calendar`, 'timeGridDay');
        const { unmount } = render(
            <WorkLogCalendarInner
                events={[]}
                initialView="dayGridMonth"
                persistenceKey="calendar"
                mobile={false}
            />,
        );
        expect(lastCalendarProps().initialView).toBe('timeGridDay');
        unmount();

        localStorage.setItem(`${CALENDAR_VIEW_KEY_PREFIX}limited`, 'timeGridDay');
        const { unmount: unmountInvalid } = render(
            <WorkLogCalendarInner
                events={[]}
                initialView="dayGridMonth"
                views={['dayGridMonth', 'listWeek']}
                persistenceKey="limited"
                mobile={false}
            />,
        );
        expect(lastCalendarProps().initialView).toBe('dayGridMonth');
        unmountInvalid();

        localStorage.setItem(`${CALENDAR_VIEW_KEY_PREFIX}calendar`, 'timeGridWeek');
        const { container } = render(
            <WorkLogCalendarInner
                events={[]}
                initialView="dayGridMonth"
                persistenceKey="calendar"
                mobile={true}
            />,
        );
        expect(lastCalendarProps().initialView).toBe('listWeek');
        expect(container.querySelector('.fc-listWeek-view')).not.toBeNull();
    });

    it('no rompe el render si localStorage lanza al leer o escribir', () => {
        const getItem = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
            throw new Error('blocked');
        });
        const setItem = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
            throw new Error('blocked');
        });

        expect(() =>
            render(
                <WorkLogCalendarInner
                    events={[]}
                    initialView="timeGridDay"
                    persistenceKey="calendar"
                    mobile={false}
                />,
            ),
        ).not.toThrow();

        expect(lastCalendarProps().slotMinTime).toBe('06:00:00');
        expect(lastCalendarProps().slotMaxTime).toBe('22:00:00');

        fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '8' } });
        expect(lastCalendarProps().slotMinTime).toBe('08:00:00');

        getItem.mockRestore();
        setItem.mockRestore();
    });
});
