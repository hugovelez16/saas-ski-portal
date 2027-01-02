import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, within, fireEvent, waitFor } from '@testing-library/react';
import { CalendarBeta, type CalendarBetaProps, type CalendarBetaView } from '@/components/work-log-calendar-beta/calendar-beta';
import { dayKey } from '@/components/work-log-calendar-beta/utils';
import { makeLog } from './fixtures';

// Spec #822, seccion 2: componente CalendarBeta (vistas Mes, Semana y Agenda).
// Hoy del sistema: 2027-01-06 (miercoles). Fechas deterministas con fake timers solo para Date.

const HOY = new Date(2027, 0, 6, 12);

const renderCalendar = (over: Partial<CalendarBetaProps> = {}) => {
    const props: CalendarBetaProps = {
        workLogs: [],
        view: 'month',
        onViewChange: vi.fn(),
        selectedDate: HOY,
        onSelectedDateChange: vi.fn(),
        variant: 'managed',
        typeLabelOf: () => 'Particular',
        canCreate: true,
        onSelectLog: vi.fn(),
        onCreate: vi.fn(),
        ...over,
    };
    const utils = render(<CalendarBeta {...props} />);
    const rerenderWith = (next: Partial<CalendarBetaProps>) =>
        utils.rerender(<CalendarBeta {...props} {...next} />);
    return { props, rerenderWith };
};

beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(HOY);
});

afterEach(() => {
    vi.useRealTimers();
});

describe('cabecera', () => {
    // Spec #822, seccion 2: una fila con anterior, fecha, siguiente y grupo Vista; etiqueta corta por vista.
    it('muestra la etiqueta de mes y el grupo de vistas con el estado pulsado', () => {
        renderCalendar({ view: 'month' });

        expect(screen.getByRole('button', { name: 'Anterior' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Siguiente' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Seleccionar fecha: ene 2027' })).toBeInTheDocument();
        const vista = screen.getByRole('group', { name: 'Vista' });
        expect(within(vista).getByRole('button', { name: 'Mes' })).toHaveAttribute('aria-pressed', 'true');
        expect(within(vista).getByRole('button', { name: 'Semana' })).toHaveAttribute('aria-pressed', 'false');
    });

    it('usa la etiqueta de dia en semana y notifica el cambio de vista', () => {
        const { props } = renderCalendar({ view: 'week' });

        expect(screen.getByRole('button', { name: 'Seleccionar fecha: 6 ene' })).toBeInTheDocument();
        fireEvent.click(screen.getByRole('button', { name: 'Agenda' }));
        expect(props.onViewChange).toHaveBeenCalledWith('agenda');
    });

    // Spec #822, seccion 2: flechas de un mes en Mes y de siete dias en Semana y Agenda.
    it('la flecha Siguiente avanza un mes en la vista Mes', () => {
        const { props } = renderCalendar({ view: 'month' });

        fireEvent.click(screen.getByRole('button', { name: 'Siguiente' }));

        expect(dayKey(vi.mocked(props.onSelectedDateChange).mock.calls[0][0])).toBe('2027-02-06');
    });

    it.each(['week', 'agenda'] as CalendarBetaView[])('en %s las flechas se mueven siete dias', (view) => {
        const { props } = renderCalendar({ view });

        fireEvent.click(screen.getByRole('button', { name: 'Siguiente' }));
        fireEvent.click(screen.getByRole('button', { name: 'Anterior' }));

        const llamadas = vi.mocked(props.onSelectedDateChange).mock.calls.map(([d]) => dayKey(d));
        expect(llamadas).toEqual(['2027-01-13', '2026-12-30']);
    });

    // Spec #822, seccion 2: boton Hoy en las tres vistas.
    it.each(['month', 'week', 'agenda'] as CalendarBetaView[])('Hoy en %s fija la fecha de hoy', (view) => {
        const { props } = renderCalendar({ view, selectedDate: new Date(2027, 2, 10, 12) });

        fireEvent.click(screen.getByRole('button', { name: 'Hoy' }));

        expect(dayKey(vi.mocked(props.onSelectedDateChange).mock.calls[0][0])).toBe('2027-01-06');
    });
});

describe('selector de fecha', () => {
    // Spec #822, seccion 2: en Mes, selector por anio y meses; al elegir, notifica y cierra.
    it('en Mes elige un mes del anio siguiente y cierra', async () => {
        const { props } = renderCalendar({ view: 'month' });

        fireEvent.click(screen.getByRole('button', { name: 'Seleccionar fecha: ene 2027' }));
        fireEvent.click(screen.getByRole('button', { name: 'Año siguiente' }));
        expect(screen.getByText('2028')).toBeInTheDocument();
        fireEvent.click(screen.getByRole('button', { name: 'marzo 2028' }));

        const elegida = vi.mocked(props.onSelectedDateChange).mock.calls[0][0];
        expect([elegida.getFullYear(), elegida.getMonth()]).toEqual([2028, 2]);
        await waitFor(() => expect(screen.queryByRole('button', { name: 'marzo 2028' })).toBeNull());
    });

    // Spec #822, seccion 2: en Semana, calendario de dia con semana desde lunes.
    it('en Semana elige un dia del calendario y notifica la fecha', () => {
        const { props } = renderCalendar({ view: 'week' });

        fireEvent.click(screen.getByRole('button', { name: 'Seleccionar fecha: 6 ene' }));
        fireEvent.click(within(screen.getByRole('grid')).getByText('15'));

        expect(dayKey(vi.mocked(props.onSelectedDateChange).mock.calls[0][0])).toBe('2027-01-15');
    });
});

describe('dias', () => {
    // Spec #822, seccion 2: nombre accesible con recuento y punto en dias con turnos.
    it('nombra los dias con su recuento de turnos y marca los que tienen turnos', () => {
        renderCalendar({
            view: 'month',
            workLogs: [makeLog(), makeLog({ startTime: '12:00:00', endTime: '13:00:00' }), makeLog({ startDate: '2027-01-07', endDate: '2027-01-07' })],
        });

        expect(screen.getByRole('button', { name: '6 de enero, 2 turnos' })).toHaveAttribute('aria-pressed', 'true');
        expect(screen.getByRole('button', { name: '7 de enero, 1 turno' })).toBeInTheDocument();
        expect(screen.getAllByTestId('day-dot')).toHaveLength(2);
    });

    // Spec #822, seccion 2: pulsar un dia solo lo selecciona; nunca crea ni abre turnos.
    it.each(['month', 'week'] as CalendarBetaView[])('en %s pulsar un dia solo lo selecciona', (view) => {
        const { props } = renderCalendar({ view, workLogs: [makeLog({ startDate: '2027-01-07', endDate: '2027-01-07' })] });

        fireEvent.click(screen.getByRole('button', { name: /^7 de enero/ }));

        expect(dayKey(vi.mocked(props.onSelectedDateChange).mock.calls[0][0])).toBe('2027-01-07');
        expect(props.onCreate).not.toHaveBeenCalled();
        expect(props.onSelectLog).not.toHaveBeenCalled();
    });
});

describe('cabecera del dia', () => {
    // Spec #822, seccion 2: h2 capitalizado; Anadir turno solo con canCreate.
    it('muestra el dia capitalizado y Añadir turno solo si canCreate', () => {
        const { props, rerenderWith } = renderCalendar({ canCreate: true });

        expect(screen.getByRole('heading', { level: 2, name: 'Miércoles, 6 de enero' })).toBeInTheDocument();
        fireEvent.click(screen.getByRole('button', { name: 'Añadir turno' }));
        expect(dayKey(vi.mocked(props.onCreate).mock.calls[0][0])).toBe('2027-01-06');

        rerenderWith({ canCreate: false });
        expect(screen.queryByRole('button', { name: 'Añadir turno' })).toBeNull();
    });
});

describe('vista Mes', () => {
    // Spec #822, seccion 2: mensaje sin turnos.
    it('sin turnos muestra el mensaje de dia vacio', () => {
        renderCalendar({ view: 'month' });

        expect(screen.getByText('No hay turnos este día.')).toBeInTheDocument();
    });

    // Spec #822, seccion 2: lista con WorkLogCard; tocar un turno llama a onSelectLog.
    it('lista los turnos del dia y al tocar uno llama a onSelectLog', () => {
        const log = makeLog();
        const { props } = renderCalendar({ view: 'month', workLogs: [log], typeLabelOf: () => 'Tutoria' });

        fireEvent.click(screen.getByText('Tutoria').closest('button')!);

        expect(props.onSelectLog).toHaveBeenCalledWith(log);
    });
});

describe('vista Agenda', () => {
    // Spec #822, seccion 2: 14 dias desde el seleccionado, "Sin turnos" y "Ver más días" suma 14.
    it('muestra 14 dias con "Sin turnos", amplia con Ver más días y se reinicia al cambiar la fecha', () => {
        const { rerenderWith } = renderCalendar({
            view: 'agenda',
            workLogs: [makeLog({ startDate: '2027-01-07', endDate: '2027-01-07' })],
        });

        const dias = () => screen.getAllByRole('region');
        expect(dias()).toHaveLength(14);
        expect(dias()[0]).toHaveAccessibleName('miércoles, 6 de enero');
        expect(screen.getAllByText('Sin turnos')).toHaveLength(13);

        fireEvent.click(screen.getByRole('button', { name: 'Ver más días' }));
        expect(dias()).toHaveLength(28);

        rerenderWith({ selectedDate: new Date(2027, 1, 1, 12) });
        expect(dias()).toHaveLength(14);
    });

    // Spec #822, seccion 2: solo la cabecera del primer dia lleva Añadir turno.
    it('solo el primer dia lleva Añadir turno', () => {
        renderCalendar({ view: 'agenda', canCreate: true });

        expect(screen.getAllByRole('button', { name: 'Añadir turno' })).toHaveLength(1);
    });
});

describe('vista Semana', () => {
    // Spec #822, seccion 2: linea de tiempo de una columna; cada turno es un boton HH:mm - HH:mm.
    it('pinta cada turno como boton con su horario y lo abre al tocarlo', () => {
        const log = makeLog({ startTime: '09:00:00', endTime: '11:00:00' });
        const { props } = renderCalendar({ view: 'week', workLogs: [log], typeLabelOf: () => 'Tutoria' });

        const linea = screen.getByRole('region', { name: 'Línea de tiempo' });
        fireEvent.click(within(linea).getByRole('button', { name: /09:00 - 11:00/ }));

        expect(props.onSelectLog).toHaveBeenCalledWith(log);
    });

    // Spec #822, seccion 2: con canCreate cada franja crea a su hora; sin canCreate no hay franjas.
    it('crea en la franja pulsada solo si canCreate', () => {
        const { props, rerenderWith } = renderCalendar({ view: 'week', canCreate: true });

        fireEvent.click(screen.getByRole('button', { name: 'Añadir turno a las 09:00' }));
        expect(vi.mocked(props.onCreate).mock.calls[0][1]).toBe('09:00');

        rerenderWith({ canCreate: false });
        expect(screen.queryAllByRole('button', { name: /Añadir turno a las/ })).toHaveLength(0);
    });

    // Spec #822, seccion 2: turnos sin hora como botones encima de la linea de tiempo.
    it('muestra los turnos de dia completo fuera de la linea de tiempo', () => {
        renderCalendar({
            view: 'week',
            workLogs: [makeLog({ startTime: null, endTime: null })],
            typeLabelOf: () => 'Dia completo',
        });

        const linea = screen.getByRole('region', { name: 'Línea de tiempo' });
        const diaCompleto = screen.getByRole('button', { name: /Dia completo/ });
        expect(linea.contains(diaCompleto)).toBe(false);
    });
});
