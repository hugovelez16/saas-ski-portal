// Issue #247: mapeo de registros de jornada (work_log) a eventos de FullCalendar.
// Los eventos no incluyen importes (R-ACC-62, R-TUR-32); el log original viaja en extendedProps.log.
import type { EventInput } from "@fullcalendar/core";

export type WorkLogEventColor = "sky" | "emerald" | "rose" | "amber" | "violet" | "orange";

export interface CalendarLog {
  id: string;
  userId: string;
  companyId: string;
  type: string;
  date: string | null;
  startDate: string | null;
  endDate: string | null;
  startTime: string | null;
  endTime: string | null;
  description: string | null;
  notes: string | null;
}

export interface WorkLogEventOptions {
  title?: string;
  color?: WorkLogEventColor;
  /** Nombre corto del monitor; se guarda en extendedProps.monitorName para la lista (#336). */
  monitorName?: string;
  /** Etiqueta visible del tipo de turno (worklog_definitions[type].label); respaldo cuando falta description. */
  typeLabel?: string;
}

const TIME_RE = /^(\d{2}):(\d{2})(?::\d{2})?$/;

function normalizeType(type: string): string {
  return type
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .trim()
    .toLowerCase();
}

export function colorForLogType(type: string): WorkLogEventColor {
  switch (normalizeType(type)) {
    case "vacaciones":
      return "emerald";
    case "baja medica":
      return "rose";
    case "asuntos propios":
      return "amber";
    case "tutorial":
      return "violet";
    default:
      return "sky";
  }
}

/** Devuelve YYYY-MM-DD de una cadena ISO, recortando la parte de hora. */
function dayOf(value: string | null): string | undefined {
  return value ? value.slice(0, 10) : undefined;
}

/** Suma un dia a una fecha YYYY-MM-DD en calendario UTC (sin desfases de zona horaria). */
function addOneDay(day: string): string {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + 1)).toISOString().slice(0, 10);
}

/** Normaliza HH:MM o HH:MM:SS a HH:MM. Devuelve null si el formato no es valido. */
function parseTime(value: string | null): string | null {
  if (!value) return null;
  const match = TIME_RE.exec(value);
  return match ? `${match[1]}:${match[2]}` : null;
}

export function workLogToEvent(log: CalendarLog, opts: WorkLogEventOptions = {}): EventInput {
  const color = opts.color ?? colorForLogType(log.type);
  const startDay = dayOf(log.date) ?? dayOf(log.startDate) ?? "";
  const lastDay = dayOf(log.endDate) ?? startDay;
  const startTime = parseTime(log.startTime);
  const endTime = parseTime(log.endTime);
  const typeLabel = opts.typeLabel?.trim() || undefined;
  const description = log.description?.trim() || undefined;

  const extendedProps: Record<string, unknown> = { log };
  if (opts.monitorName !== undefined) {
    extendedProps.monitorName = opts.monitorName;
  }
  if (typeLabel !== undefined) {
    extendedProps.typeLabel = typeLabel;
  }

  const event: EventInput = {
    id: log.id,
    title: opts.title || description || typeLabel || log.type,
    classNames: [`fc-event-${color}`],
    extendedProps,
    allDay: startTime === null,
  };

  if (startTime === null) {
    // Evento de dia completo; el end de FullCalendar es exclusivo.
    event.start = startDay;
    if (lastDay > startDay) {
      event.end = addOneDay(lastDay);
    }
    return event;
  }

  event.start = `${startDay}T${startTime}:00`;
  if (endTime !== null) {
    const endDay = lastDay >= startDay ? lastDay : startDay;
    const endsLater = endDay > startDay || endTime > startTime;
    if (endsLater) {
      event.end = `${endDay}T${endTime}:00`;
    }
  }
  return event;
}
