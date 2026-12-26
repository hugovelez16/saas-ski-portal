import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { render, screen, fireEvent, cleanup, waitFor } from '@testing-library/react';
import { WorkLogCalendarInner } from '../work-log-calendar';
import { workLogToEvent, type CalendarLog } from '../work-log-events';
import { useMobileLayout } from '@/hooks/use-mobile-layout';

vi.mock('@/hooks/use-mobile-layout', () => ({
    useMobileLayout: vi.fn(),
}));

const mockedUseMobileLayout = vi.mocked(useMobileLayout);
const cssSource = readFileSync(path.resolve(__dirname, '../work-log-calendar.css'), 'utf8');

const pad = (n: number) => String(n).padStart(2, '0');
const localDateStr = (date: Date) =>
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;

const makeLog = (dateStr: string, description: string): CalendarLog => ({
    id: crypto.randomUUID(),
    userId: crypto.randomUUID(),
    companyId: crypto.randomUUID(),
    type: 'particular',
    date: dateStr,
    startDate: dateStr,
    endDate: dateStr,
    startTime: '09:00',
    endTime: '11:00',
    description,
    notes: null,
});

describe('WorkLogCalendarInner en movil (#303)', () => {
    beforeEach(() => {
        mockedUseMobileLayout.mockReturnValue(true);
    });

    afterEach(() => {
        cleanup();
        mockedUseMobileLayout.mockReset();
    });

    it('aplica la clase movil y mapea Semana a listWeek sin mostrar un cuarto boton Lista', () => {
        const { container } = render(
            <WorkLogCalendarInner
                events={[]}
                views={['dayGridMonth', 'timeGridWeek', 'timeGridDay', 'listWeek']}
            />,
        );

        const wrapper = container.firstElementChild as HTMLElement;
        expect(wrapper).toHaveClass('work-log-calendar--mobile');

        expect(screen.getByRole('button', { name: 'Hoy' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Mes' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Semana' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Día' })).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: 'Lista' })).toBeNull();
    }, 15000);

    it('al pulsar Semana muestra la lista semanal legible y dispara onEventClick al pulsar un turno', async () => {
        const today = new Date();
        const log = makeLog(localDateStr(today), 'Clase en lista semanal');
        const onEventClick = vi.fn();

        const { container } = render(
            <WorkLogCalendarInner
                events={[workLogToEvent(log)]}
                views={['dayGridMonth', 'timeGridWeek', 'timeGridDay', 'listWeek']}
                onEventClick={onEventClick}
            />,
        );

        fireEvent.click(screen.getByRole('button', { name: 'Semana' }));

        expect(container.querySelector('.fc-listWeek-view')).not.toBeNull();
        const eventTitle = await screen.findByText('Clase en lista semanal');
        fireEvent.click(eventTitle);

        expect(onEventClick).toHaveBeenCalledTimes(1);
        expect(onEventClick.mock.calls[0][0]).toBe(log);
    });

    it('al pulsar Dia activa la vista diaria fc-timeGridDay-view', () => {
        const { container } = render(
            <WorkLogCalendarInner
                events={[]}
                views={['dayGridMonth', 'timeGridWeek', 'timeGridDay', 'listWeek']}
            />,
        );

        fireEvent.click(screen.getByRole('button', { name: 'Día' }));
        expect(container.querySelector('.fc-timeGridDay-view')).not.toBeNull();
    });

    it('en vista mes compacta marca los dias con turnos y llama a onDaySelect al pulsar un dia', () => {
        const now = new Date();
        const year = now.getFullYear();
        const month = now.getMonth();
        const dayWithLog = new Date(year, month, 10);
        const dayWithoutLog = new Date(year, month, 12);
        const log = makeLog(localDateStr(dayWithLog), 'Clase marcada');
        const onDaySelect = vi.fn();

        const { container } = render(
            <WorkLogCalendarInner
                events={[workLogToEvent(log)]}
                selectedDate={localDateStr(dayWithLog)}
                onDaySelect={onDaySelect}
            />,
        );

        const dayWithCell = container.querySelector(`[data-date="${localDateStr(dayWithLog)}"]`);
        const dayWithoutCell = container.querySelector(`[data-date="${localDateStr(dayWithoutLog)}"]`);

        expect(dayWithCell).not.toBeNull();
        expect(dayWithoutCell).not.toBeNull();
        expect(dayWithCell!.querySelector('.work-log-day-dot')).not.toBeNull();
        expect(dayWithoutCell!.querySelector('.work-log-day-dot')).toBeNull();

        const selectedButton = dayWithCell!.querySelector('.work-log-mobile-day-btn');
        expect(selectedButton).toHaveAttribute('aria-pressed', 'true');

        const otherButton = dayWithoutCell!.querySelector('.work-log-mobile-day-btn');
        expect(otherButton).not.toBeNull();
        fireEvent.click(otherButton!);

        expect(onDaySelect).toHaveBeenCalledTimes(1);
        expect(localDateStr(onDaySelect.mock.calls[0][0])).toBe(localDateStr(dayWithoutLog));
    });

    it('en escritorio mantiene las 4 vistas y no aplica la clase movil', () => {
        mockedUseMobileLayout.mockReturnValue(false);
        const { container } = render(
            <WorkLogCalendarInner
                events={[]}
                views={['dayGridMonth', 'timeGridWeek', 'timeGridDay', 'listWeek']}
            />,
        );

        const wrapper = container.firstElementChild as HTMLElement;
        expect(wrapper).not.toHaveClass('work-log-calendar--mobile');

        expect(screen.getByRole('button', { name: 'Mes' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Semana' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Día' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Lista' })).toBeInTheDocument();

        const fcRoot = container.querySelector('.fc') as HTMLElement | null;
        expect(fcRoot?.style.height).toBe('100%');
    });

    it('work-log-calendar.css corrige min-width, barra en dos filas, objetivos de 44px y no usa indigo', () => {
        expect(cssSource).not.toContain('indigo');
        expect(cssSource).toMatch(/\.work-log-calendar\.work-log-calendar--mobile\s+\.fc\s*\{[^}]*min-width:\s*0/);
        expect(cssSource).toMatch(/\.work-log-calendar--mobile\s+\.fc\s+\.fc-header-toolbar\s*\{[^}]*display:\s*grid/);
        expect(cssSource).toMatch(/\.work-log-calendar--mobile\s+\.fc\s+\.fc-header-toolbar\s+\.fc-toolbar-chunk:nth-child\(3\)\s*\{[^}]*grid-column:\s*1\s*\/\s*-1/);
        expect(cssSource).toMatch(/\.work-log-calendar--mobile\s+\.fc\s+\.fc-button\s*\{[^}]*min-height:\s*2\.75rem/);
        expect(cssSource).toMatch(/\.work-log-calendar--mobile\s+(?:\.fc\s+)?\.fc-timegrid-event\s*\{[^}]*min-height:\s*2\.75rem/);
        expect(cssSource).toMatch(/\.work-log-calendar--compact-month\s+\.fc\s+\.fc-dayGridMonth-view\s+\.fc-daygrid-day-events/);
    });

    it('al cambiar a vista Dia con onDaySelect desactiva compact-month y mantiene visibles los turnos allDay', async () => {
        const todayStr = localDateStr(new Date());
        const allDayLog: CalendarLog = {
            ...makeLog(todayStr, 'Cursillo dia completo'),
            startTime: null,
            endTime: null,
        };
        const onEventClick = vi.fn();

        const { container } = render(
            <WorkLogCalendarInner
                events={[workLogToEvent(allDayLog)]}
                views={['dayGridMonth', 'timeGridWeek', 'timeGridDay', 'listWeek']}
                onDaySelect={vi.fn()}
                onEventClick={onEventClick}
            />,
        );

        expect(container.firstElementChild).toHaveClass('work-log-calendar--compact-month');

        fireEvent.click(screen.getByRole('button', { name: 'Día' }));

        expect(container.firstElementChild).not.toHaveClass('work-log-calendar--compact-month');
        const dayView = container.querySelector('.fc-timeGridDay-view');
        expect(dayView).not.toBeNull();
        expect(dayView!.querySelector('.work-log-mobile-day-btn')).toBeNull();

        const title = await screen.findByText('Cursillo dia completo');
        fireEvent.click(title);
        expect(onEventClick).toHaveBeenCalledTimes(1);
        expect(onEventClick.mock.calls[0][0]).toBe(allDayLog);
    });

    it('sin onDaySelect en movil conserva height 100% para no desbordar contenedores fijos', () => {
        const { container } = render(
            <WorkLogCalendarInner
                events={[]}
                views={['dayGridMonth', 'timeGridWeek', 'timeGridDay', 'listWeek']}
            />,
        );

        const fcRoot = container.querySelector('.fc') as HTMLElement | null;
        expect(fcRoot?.style.height).toBe('100%');

        fireEvent.click(screen.getByRole('button', { name: 'Semana' }));
        expect(fcRoot?.style.height).toBe('100%');
    });
});

describe('WorkLogCalendarInner en movil sin vista horaria y etiquetas (#340)', () => {
    beforeEach(() => {
        mockedUseMobileLayout.mockReturnValue(true);
    });

    afterEach(() => {
        cleanup();
        mockedUseMobileLayout.mockReset();
    });

    it('cuando views es [dayGridMonth, listWeek], oculta el boton Dia y Semana renderiza listWeek', () => {
        const { container } = render(
            <WorkLogCalendarInner
                events={[]}
                views={['dayGridMonth', 'listWeek']}
            />,
        );

        expect(screen.getByRole('button', { name: 'Hoy' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Mes' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Semana' })).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: 'Día' })).toBeNull();

        fireEvent.click(screen.getByRole('button', { name: 'Semana' }));
        expect(container.querySelector('.fc-listWeek-view')).not.toBeNull();
    });

    it('si estaba en timeGridDay y views pasa a [dayGridMonth, listWeek], vuelve a dayGridMonth y oculta Dia', () => {
        const { container, rerender } = render(
            <WorkLogCalendarInner
                events={[]}
                views={['dayGridMonth', 'timeGridWeek', 'timeGridDay', 'listWeek']}
            />,
        );

        fireEvent.click(screen.getByRole('button', { name: 'Día' }));
        expect(container.querySelector('.fc-timeGridDay-view')).not.toBeNull();

        rerender(
            <WorkLogCalendarInner
                events={[]}
                views={['dayGridMonth', 'listWeek']}
            />,
        );

        expect(container.querySelector('.fc-dayGridMonth-view')).not.toBeNull();
        expect(screen.queryByRole('button', { name: 'Día' })).toBeNull();
    });

    it('en listWeek muestra typeLabel una sola vez sin descripcion y junto a description cuando existe', async () => {
        const todayStr = localDateStr(new Date());
        const logSinDesc: CalendarLog = {
            ...makeLog(todayStr, ''),
            type: 'curso_semanal',
            startTime: null,
            endTime: null,
            description: null,
        };
        const logConDesc: CalendarLog = {
            ...makeLog(todayStr, 'Grupo A'),
            type: 'curso_semanal',
            startTime: null,
            endTime: null,
        };

        const { rerender } = render(
            <WorkLogCalendarInner
                events={[workLogToEvent(logSinDesc, { typeLabel: 'Curso semanal' })]}
                initialView="listWeek"
                views={['dayGridMonth', 'listWeek']}
            />,
        );

        expect(await screen.findByText('Curso semanal')).toBeInTheDocument();
        expect(screen.queryByText('curso_semanal')).toBeNull();

        rerender(
            <WorkLogCalendarInner
                events={[workLogToEvent(logConDesc, { typeLabel: 'Curso semanal' })]}
                initialView="listWeek"
                views={['dayGridMonth', 'listWeek']}
            />,
        );

        expect(await screen.findByText('Grupo A')).toBeInTheDocument();
        expect(screen.getByText('Curso semanal')).toBeInTheDocument();
        expect(screen.queryByText('curso_semanal')).toBeNull();
    });

    // #491: la vista lista muestra la etiqueta del tipo, nunca la clave.
    it('en escritorio en listWeek muestra typeLabel como tipo y nunca la clave', async () => {
        mockedUseMobileLayout.mockReturnValue(false);
        const todayStr = localDateStr(new Date());
        const logSinDesc: CalendarLog = {
            ...makeLog(todayStr, ''),
            type: 'curso_semanal',
            startTime: null,
            endTime: null,
            description: null,
        };
        const logConDesc: CalendarLog = {
            ...makeLog(todayStr, 'Grupo A'),
            type: 'curso_semanal',
            startTime: null,
            endTime: null,
        };

        const { container, rerender } = render(
            <WorkLogCalendarInner
                events={[workLogToEvent(logSinDesc, { typeLabel: 'Curso semanal' })]}
                initialView="listWeek"
                mobile={false}
            />,
        );

        await waitFor(() => {
            expect(container.querySelector('.work-log-event-type')?.textContent).toBe('Curso semanal');
        });
        expect(screen.queryByText('curso_semanal')).toBeNull();

        rerender(
            <WorkLogCalendarInner
                events={[workLogToEvent(logConDesc, { typeLabel: 'Curso semanal' })]}
                initialView="listWeek"
                mobile={false}
            />,
        );

        expect(await screen.findByText('Grupo A')).toBeInTheDocument();
        expect(container.querySelector('.work-log-event-type')?.textContent).toBe('Curso semanal');
        expect(screen.queryByText('curso_semanal')).toBeNull();
    });
});
