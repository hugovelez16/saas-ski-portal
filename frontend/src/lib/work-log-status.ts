import {
    endOfWeek,
    format,
    isSameMonth,
    isValid,
    isWithinInterval,
    parse,
    startOfWeek,
} from "date-fns";
import type { WorkLog } from "@/lib/types";

// Issue #302: logica pura de estado y agregados de turnos para el dashboard movil.
// Todas las fechas se interpretan en hora local.

export type WorkLogStatus = "live" | "next" | "done";

const DATE_FORMAT = "yyyy-MM-dd";

const dateOnly = (value: string): Date => parse(value.slice(0, 10), DATE_FORMAT, new Date());

const toStart = (log: WorkLog): Date => {
    const time = log.startTime ?? "00:00";
    return parse(`${log.startDate.slice(0, 10)} ${time}`, "yyyy-MM-dd HH:mm", new Date());
};

const toEnd = (log: WorkLog): Date => {
    const endDate = (log.endDate || log.startDate).slice(0, 10);
    if (log.endTime) {
        return parse(`${endDate} ${log.endTime}`, "yyyy-MM-dd HH:mm", new Date());
    }
    return parse(`${endDate} 23:59:59`, "yyyy-MM-dd HH:mm:ss", new Date());
};

const hoursOf = (log: WorkLog): number => Number(log.durationHours || log.duration || 0) || 0;

const amountOf = (log: WorkLog): number => Number(log.netAmount ?? log.grossAmount ?? log.amount) || 0;

/** Estado de un turno respecto a `now`: antes del inicio, en curso o terminado. */
export function getWorkLogStatus(log: WorkLog, now: Date): WorkLogStatus {
    const start = toStart(log);
    const end = toEnd(log);
    if (isValid(start) && now.getTime() < start.getTime()) return "next";
    if (isValid(end) && now.getTime() > end.getTime()) return "done";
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
 * Metricas de empresa autonoma sobre los turnos del mes de `selectedDate`.
 * `_now` se conserva en la firma por compatibilidad; los agregados no dependen de la hora.
 */
export function getAutonomousStats(logs: WorkLog[], _now: Date, selectedDate: Date) {
    let monthHours = 0;
    let shiftCount = 0;
    let monthAmount = 0;
    const activeDayKeys = new Set<string>();

    for (const log of logs) {
        if (!isSameMonth(dateOnly(log.startDate), selectedDate)) continue;
        monthHours += hoursOf(log);
        shiftCount += 1;
        monthAmount += amountOf(log);
        activeDayKeys.add(log.startDate.slice(0, 10));
    }
    return { monthHours, shiftCount, monthAmount, activeDays: activeDayKeys.size };
}
