// Issue #247: mapeo de registros de jornada (work_log) a eventos de FullCalendar.
import { describe, it, expect } from 'vitest';
import {
    colorForLogType,
    workLogToEvent,
    type CalendarLog,
} from '../work-log-events';

const baseLog = (over: Partial<CalendarLog> = {}): CalendarLog => ({
    id: 'log-1',
    userId: 'user-1',
    companyId: 'company-1',
    type: 'Turno',
    date: '2026-03-10',
    startDate: null,
    endDate: null,
    startTime: null,
    endTime: null,
    description: null,
    notes: null,
    ...over,
});

describe('colorForLogType', () => {
    // Mapeo de colores por tipo de registro (especificacion de #247)
    it('asigna emerald a Vacaciones', () => {
        expect(colorForLogType('Vacaciones')).toBe('emerald');
    });

    it('asigna rose a Baja medica', () => {
        expect(colorForLogType('Baja médica')).toBe('rose');
    });

    it('asigna amber a Asuntos propios', () => {
        expect(colorForLogType('Asuntos propios')).toBe('amber');
    });

    it('asigna violet a tutorial', () => {
        expect(colorForLogType('tutorial')).toBe('violet');
    });

    it('asigna sky a cualquier otro tipo', () => {
        expect(colorForLogType('Turno')).toBe('sky');
        expect(colorForLogType('tipo-desconocido')).toBe('sky');
    });
});

describe('workLogToEvent: identidad, titulo y clases', () => {
    // Forma base del evento (especificacion de #247)
    it('usa el id del log y conserva el log original por referencia en extendedProps', () => {
        const log = baseLog();
        const event = workLogToEvent(log);
        expect(event.id).toBe('log-1');
        expect(event.extendedProps?.log).toBe(log);
    });

    it('usa description como titulo por defecto', () => {
        const event = workLogToEvent(baseLog({ description: 'Clase de esqui' }));
        expect(event.title).toBe('Clase de esqui');
    });

    it('usa type como titulo cuando description esta vacia', () => {
        const event = workLogToEvent(baseLog({ description: null, type: 'Turno' }));
        expect(event.title).toBe('Turno');
    });

    it('prioriza opts.title sobre description', () => {
        const event = workLogToEvent(baseLog({ description: 'Descripcion' }), {
            title: 'Titulo forzado',
        });
        expect(event.title).toBe('Titulo forzado');
    });

    it('incluye la clase fc-event-<color> derivada del tipo', () => {
        const event = workLogToEvent(baseLog({ type: 'Vacaciones', date: '2026-03-10' }));
        expect(event.classNames).toContain('fc-event-emerald');
    });

    it('usa opts.color sobre el color por tipo', () => {
        const event = workLogToEvent(baseLog({ type: 'Vacaciones' }), { color: 'orange' });
        expect(event.classNames).toContain('fc-event-orange');
        expect(event.classNames).not.toContain('fc-event-emerald');
    });
});

describe('workLogToEvent: fechas sin horas', () => {
    // R-TUR-32 no aplica aqui; reglas de fechas de #247
    it('un solo dia: allDay true, start = dia, end indefinido', () => {
        const event = workLogToEvent(baseLog({ date: '2026-03-10' }));
        expect(event.allDay).toBe(true);
        expect(event.start).toBe('2026-03-10');
        expect(event.end).toBeUndefined();
    });

    it('usa startDate cuando date no esta presente', () => {
        const event = workLogToEvent(
            baseLog({ date: null, startDate: '2026-04-02', endDate: '2026-04-02' }),
        );
        expect(event.start).toBe('2026-04-02');
        expect(event.end).toBeUndefined();
        expect(event.allDay).toBe(true);
    });

    it('recorta el dia base a 10 caracteres', () => {
        const event = workLogToEvent(baseLog({ date: '2026-03-10T00:00:00Z' }));
        expect(event.start).toBe('2026-03-10');
    });

    it('multidia: end es endDate + 1 dia en formato exclusivo', () => {
        const event = workLogToEvent(
            baseLog({
                type: 'tutorial',
                date: null,
                startDate: '2026-03-10',
                endDate: '2026-03-12',
            }),
        );
        expect(event.allDay).toBe(true);
        expect(event.start).toBe('2026-03-10');
        expect(event.end).toBe('2026-03-13');
    });

    it('multidia con cambio de mes: 2026-01-30 a 2026-01-31 termina en 2026-02-01', () => {
        const event = workLogToEvent(
            baseLog({ type: 'Vacaciones', date: null, startDate: '2026-01-30', endDate: '2026-01-31' }),
        );
        expect(event.start).toBe('2026-01-30');
        expect(event.end).toBe('2026-02-01');
    });

    it('multidia con cambio de anio: endDate 2026-12-31 termina en 2027-01-01', () => {
        const event = workLogToEvent(
            baseLog({ type: 'Vacaciones', date: null, startDate: '2026-12-30', endDate: '2026-12-31' }),
        );
        expect(event.end).toBe('2027-01-01');
    });
});

describe('workLogToEvent: fechas con horas', () => {
    // Eventos con horas: start y end con hora local (#247)
    it('con startTime y endTime HH:MM: allDay false, start y end con hora', () => {
        const event = workLogToEvent(
            baseLog({ date: '2026-03-10', startTime: '09:00', endTime: '14:30' }),
        );
        expect(event.allDay).toBe(false);
        expect(event.start).toBe('2026-03-10T09:00:00');
        expect(event.end).toBe('2026-03-10T14:30:00');
    });

    it('normaliza HH:MM:SS a HH:MM', () => {
        const event = workLogToEvent(
            baseLog({ date: '2026-03-10', startTime: '09:00:00', endTime: '14:30:00' }),
        );
        expect(event.start).toBe('2026-03-10T09:00:00');
        expect(event.end).toBe('2026-03-10T14:30:00');
    });

    it('omite end cuando endTime es igual a startTime', () => {
        const event = workLogToEvent(
            baseLog({ date: '2026-03-10', startTime: '10:00', endTime: '10:00' }),
        );
        expect(event.allDay).toBe(false);
        expect(event.end).toBeUndefined();
    });

    it('omite end cuando endTime es anterior a startTime', () => {
        const event = workLogToEvent(
            baseLog({ date: '2026-03-10', startTime: '15:00', endTime: '09:00' }),
        );
        expect(event.end).toBeUndefined();
    });

    it('trata horas invalidas como ausencia de horas', () => {
        const event = workLogToEvent(
            baseLog({ date: '2026-03-10', startTime: 'xx:yy', endTime: '14:30' }),
        );
        expect(event.allDay).toBe(true);
        expect(event.start).toBe('2026-03-10');
        expect(event.end).toBeUndefined();
    });
});

describe('workLogToEvent: importes fuera del evento', () => {
    // Los importes solo se ven con permiso (R-ACC-62, R-TUR-32); el evento no los incluye
    it('no incluye netAmount ni grossAmount en el title', () => {
        const log = {
            ...baseLog({ description: 'Turno manana' }),
            netAmount: 100.5,
            grossAmount: 121.6,
        } as CalendarLog;
        const event = workLogToEvent(log);
        expect(String(event.title)).not.toContain('100');
        expect(String(event.title)).not.toContain('121');
        expect(event).not.toHaveProperty('netAmount');
        expect(event).not.toHaveProperty('grossAmount');
    });

    it('extendedProps.log conserva las claves de importe del log original', () => {
        const log = {
            ...baseLog(),
            netAmount: 100.5,
            grossAmount: 121.6,
        } as CalendarLog;
        const event = workLogToEvent(log);
        expect(event.extendedProps?.log).toBe(log);
        expect(event.extendedProps?.log).toHaveProperty('netAmount', 100.5);
    });
});
