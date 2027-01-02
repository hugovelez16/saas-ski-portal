import {
    endOfWeek,
    format,
    isSameMonth,
    isValid,
    isWithinInterval,
    parse,
    startOfWeek,
} from "date-fns";
import type { WorkLog, WorkLogSummary } from "@/lib/types";

// Issue #302: logica pura de estado y agregados de turnos para el dashboard movil.
// Todas las fechas se interpretan en hora local.

export type WorkLogStatus = "live" | "next" | "done" | "unknown";

const DATE_FORMAT = "yyyy-MM-dd";
const DATE_TIME_FORMAT = "yyyy-MM-dd HH:mm:ss";

const dateOnly = (value: string): Date => parse(value.slice(0, 10), DATE_FORMAT, new Date());

// La API devuelve "HH:mm:ss" (a veces con fraccion) o "HH:mm". Se lleva a "HH:mm:ss".
const normalizeTime = (value: string): string => (value.length === 5 ? `${value}:00` : value.slice(0, 8));

const toStart = (log: WorkLog): Date => {
    const time = log.startTime ? normalizeTime(log.startTime) : "00:00:00";
    return parse(`${log.startDate.slice(0, 10)} ${time}`, DATE_TIME_FORMAT, new Date());
};

const toEnd = (log: WorkLog): Date => {
    const endDate = (log.endDate || log.startDate).slice(0, 10);
    const time = log.endTime ? normalizeTime(log.endTime) : "23:59:59";
    return parse(`${endDate} ${time}`, DATE_TIME_FORMAT, new Date());
};

const hoursOf = (log: WorkLog): number => Number(log.durationHours || log.duration || 0) || 0;

/**
 * Estado de un turno respecto a `now`: antes del inicio (next), en curso (live) o terminado (done).
 * Devuelve "unknown" (estado neutro, se muestra como "Sin estado") si el inicio o el fin no se
 * pueden interpretar a partir de fecha y hora, en lugar de asumir un estado.
 */
export function getWorkLogStatus(log: WorkLog, now: Date): WorkLogStatus {
    const start = toStart(log);
    const end = toEnd(log);
    if (!isValid(start) || !isValid(end)) return "unknown";
    if (now.getTime() < start.getTime()) return "next";
    if (now.getTime() > end.getTime()) return "done";
    return "live";
}

/** Turnos cuya fecha de inicio es el dia local de `now`, ordenados por hora de inicio. */
export function getTodayLogs(logs: WorkLog[], now: Date): WorkLog[] {
    const today = format(now, DATE_FORMAT);
    return logs
        .filter((log) => log.startDate.slice(0, 10) === today)
        .sort((a, b) => (a.startTime ?? "00:00").localeCompare(b.startTime ?? "00:00"));
}

/** Turnos mas recientes primero, recortados a `limit`. */
export function getRecentLogs(logs: WorkLog[], limit = 5): WorkLog[] {
    const key = (log: WorkLog) => `${log.startDate.slice(0, 10)} ${log.startTime ?? "00:00"}`;
    return [...logs].sort((a, b) => key(b).localeCompare(key(a))).slice(0, limit);
}

/** Metricas de empresa gestionada: horas de la semana (lunes-domingo) de `now` y turnos del mes de `selectedDate`. */
export function getManagedStats(logs: WorkLog[], now: Date, selectedDate: Date) {
    const weekStart = startOfWeek(now, { weekStartsOn: 1 });
    const weekEnd = endOfWeek(now, { weekStartsOn: 1 });

    let weekHours = 0;
    let monthCount = 0;
    for (const log of logs) {
        const date = dateOnly(log.startDate);
        if (isWithinInterval(date, { start: weekStart, end: weekEnd })) {
            weekHours += hoursOf(log);
        }
        if (isSameMonth(date, selectedDate)) {
            monthCount += 1;
        }
    }
    return { weekHours, monthCount };
}

/**
 * Metricas del mes para la vista movil autonoma. Salen de `totals` del resumen del servidor
 * (GET /work-logs/summary), sin sumar turnos en cliente. Sin resumen todo vale 0.
 */
export function getSummaryStats(summary: WorkLogSummary | undefined) {
    const totals = summary?.totals;
    return {
        monthHours: totals?.totalHours ?? 0,
        monthDays: totals?.totalDays ?? 0,
        fixedCount: totals?.fixedCount ?? 0,
        shiftCount: totals?.logsCount ?? 0,
        monthNet: totals?.totalNet ?? 0,
        monthGross: totals?.totalGross ?? 0,
        activeDays: totals?.uniqueDays ?? 0,
    };
}
