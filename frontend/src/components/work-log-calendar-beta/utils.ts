// Issue #822: utilidades puras del calendario movil beta.
import { addDays, endOfMonth, endOfWeek, format, startOfMonth, startOfWeek } from "date-fns";
import type { WorkLog } from "@/lib/types";

const DAY_MINUTES = 24 * 60;
const DEFAULT_DURATION_MIN = 60;

export interface TimelineItem {
  log: WorkLog;
  startMin: number;
  endMin: number;
  lane: number;
  lanes: number;
}

export function dayKey(date: Date): string {
  return format(date, "yyyy-MM-dd");
}

export function logsForDay(logs: WorkLog[], date: Date): WorkLog[] {
  const key = dayKey(date);
  return logs
    .filter((log) => {
      const start = (log.startDate || log.date || "").slice(0, 10);
      const end = (log.endDate || start).slice(0, 10);
      if (!start) return false;
      return start <= key && key <= end;
    })
    .sort((a, b) => (a.startTime ?? "00:00").localeCompare(b.startTime ?? "00:00"));
}

export function buildMonthGrid(date: Date): Date[] {
  const first = startOfWeek(startOfMonth(date), { weekStartsOn: 1 });
  const last = endOfWeek(endOfMonth(date), { weekStartsOn: 1 });
  const days: Date[] = [];
  for (let day = first; day <= last; day = addDays(day, 1)) {
    days.push(day);
  }
  return days;
}

export function buildWeek(date: Date): Date[] {
  const monday = startOfWeek(date, { weekStartsOn: 1 });
  return Array.from({ length: 7 }, (_, index) => addDays(monday, index));
}

const toMinutes = (time: string): number => {
  const [hours, minutes] = time.split(":").map(Number);
  return hours * 60 + (minutes || 0);
};

// Sin fin o con fin no posterior al inicio dura 60 minutos, sin pasar de medianoche.
const timeSpan = (log: WorkLog & { startTime: string }) => {
  const startMin = toMinutes(log.startTime);
  const end = log.endTime ? toMinutes(log.endTime) : 0;
  const endMin = end > startMin ? end : Math.min(startMin + DEFAULT_DURATION_MIN, DAY_MINUTES);
  return { startMin, endMin };
};

const hasStartTime = (log: WorkLog): log is WorkLog & { startTime: string } => Boolean(log.startTime);

export function timelineRange(
  logs: WorkLog[],
  preference: { start: number; end: number },
): { start: number; end: number } {
  return logs.filter(hasStartTime).reduce(
    (range, log) => {
      const { startMin, endMin } = timeSpan(log);
      return {
        start: Math.min(range.start, Math.floor(startMin / 60)),
        end: Math.max(range.end, Math.ceil(endMin / 60)),
      };
    },
    { start: preference.start, end: preference.end },
  );
}

export function layoutTimeline(logs: WorkLog[]): TimelineItem[] {
  const items: TimelineItem[] = logs
    .filter(hasStartTime)
    .map((log) => ({ log, ...timeSpan(log), lane: 0, lanes: 1 }));

  let group: TimelineItem[] = [];
  let laneEnds: number[] = [];
  const closeGroup = () => {
    for (const item of group) item.lanes = laneEnds.length;
    group = [];
    laneEnds = [];
  };

  for (const item of [...items].sort((a, b) => a.startMin - b.startMin)) {
    if (laneEnds.every((end) => end <= item.startMin)) closeGroup();
    const free = laneEnds.findIndex((end) => end <= item.startMin);
    item.lane = free === -1 ? laneEnds.length : free;
    laneEnds[item.lane] = item.endMin;
    group.push(item);
  }
  closeGroup();

  return items;
}
