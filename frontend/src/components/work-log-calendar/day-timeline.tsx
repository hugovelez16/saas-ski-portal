"use client";

import { useEffect, useMemo, useState } from "react";
import { addDays, format, startOfDay, subDays } from "date-fns";
import { es } from "date-fns/locale";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  getCalendarHoursPreference,
  setCalendarHoursPreference,
  type CalendarHoursRange,
} from "@/lib/calendar-preferences";
import { cn, formatCurrency } from "@/lib/utils";
import { getWorklogTypeLabel } from "@/lib/worklog-definitions";
import { CalendarDatePicker } from "./calendar-date-picker";
import { CalendarHoursSelector } from "./calendar-hours-selector";
import { colorForMember } from "./monitor-colors";
import type { WorkLogEventColor } from "./work-log-events";
import { canSeeAmounts, type CalendarViewer } from "./work-log-visibility";

export interface DayTimelineMember {
  id: string;
  firstName?: string | null;
  lastName?: string | null;
  isActive?: boolean;
  relationIsActive?: boolean;
  sortOrder?: number;
}

export interface DayTimelineLog {
  id: string;
  userId: string;
  companyId: string;
  type: string;
  date?: string | null;
  startDate?: string | null;
  endDate?: string | null;
  startTime?: string | null;
  endTime?: string | null;
  description?: string | null;
  notes?: string | null;
  netAmount?: number | null;
  grossAmount?: number | null;
  amount?: number | null;
}

export interface DayTimelineSlotClick {
  userId: string;
  date: Date;
  allDay: boolean;
}

export interface DayTimelineProps {
  date: Date;
  members: DayTimelineMember[];
  logs: DayTimelineLog[];
  viewer: CalendarViewer;
  selectedMemberId?: string;
  orderedMemberIds?: string[];
  startHour?: number;
  endHour?: number;
  now?: Date;
  onDateChange?: (date: Date) => void;
  onEventClick?: (log: DayTimelineLog) => void;
  onSlotClick?: (info: DayTimelineSlotClick) => void;
  /** Definiciones de tipos de turno de la empresa, para mostrar la etiqueta del tipo. */
  worklogDefinitions?: Record<string, any> | null;
  className?: string;
}

export type ClassifiedLog =
  | { kind: "all-day"; log: DayTimelineLog }
  | { kind: "timed"; log: DayTimelineLog; startMin: number; endMin: number; timeLabel: string };

const TIME_RE = /^(\d{2}):(\d{2})(?::\d{2})?$/;
const LANE_HEIGHT = 36;
const BAR_HEIGHT = 30;
const TRACK_PADDING_Y = 4;
// Ancho de la columna de monitores: 44 px (area tactil minima) en movil y 176 px
// desde `sm`. Se expone como variable CSS para que cabecera, filas, indicador de
// hora y ancho minimo de la rejilla queden alineados con un unico valor.
const MONITOR_COL_VAR = "var(--monitor-col)";
const HOUR_COL_MIN_WIDTH = 56;

const COLOR_STYLES: Record<WorkLogEventColor, { bar: string; dot: string }> = {
  sky: {
    bar: "bg-sky-100 border-sky-300 text-sky-900 hover:bg-sky-200/80",
    dot: "bg-sky-500",
  },
  emerald: {
    bar: "bg-emerald-100 border-emerald-300 text-emerald-900 hover:bg-emerald-200/80",
    dot: "bg-emerald-500",
  },
  rose: {
    bar: "bg-rose-100 border-rose-300 text-rose-900 hover:bg-rose-200/80",
    dot: "bg-rose-500",
  },
  amber: {
    bar: "bg-amber-100 border-amber-300 text-amber-900 hover:bg-amber-200/80",
    dot: "bg-amber-500",
  },
  violet: {
    bar: "bg-violet-100 border-violet-300 text-violet-900 hover:bg-violet-200/80",
    dot: "bg-violet-500",
  },
  orange: {
    bar: "bg-orange-100 border-orange-300 text-orange-900 hover:bg-orange-200/80",
    dot: "bg-orange-500",
  },
};

function dayOf(value: string | null | undefined): string | null {
  return value ? value.slice(0, 10) : null;
}

function addOneDayKey(dayKey: string): string {
  const [y, m, d] = dayKey.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + 1)).toISOString().slice(0, 10);
}

function parseMinutes(value: string | null | undefined): { minutes: number; label: string } | null {
  if (!value) return null;
  const match = TIME_RE.exec(value);
  if (!match) return null;
  const hours = Number(match[1]);
  const mins = Number(match[2]);
  if (hours > 24 || mins > 59 || (hours === 24 && mins > 0)) return null;
  return { minutes: hours * 60 + mins, label: `${match[1]}:${match[2]}` };
}

/**
 * Clasifica un turno para un dia concreto (YYYY-MM-DD), recortando cruces de medianoche
 * y separando los turnos sin horas en "all-day".
 */
export function classifyLogForDay(log: DayTimelineLog, dayKey: string): ClassifiedLog | null {
  const startDay = dayOf(log.date) ?? dayOf(log.startDate);
  if (!startDay) return null;
  const rawEndDay = dayOf(log.endDate) ?? startDay;

  const parsedStart = parseMinutes(log.startTime);
  const parsedEnd = parseMinutes(log.endTime);

  if (!parsedStart && !parsedEnd) {
    const endDay = rawEndDay >= startDay ? rawEndDay : startDay;
    if (dayKey < startDay || dayKey > endDay) return null;
    return { kind: "all-day", log };
  }

  const sMin = parsedStart ? parsedStart.minutes : 0;
  const eMin = parsedEnd ? parsedEnd.minutes : 1440;
  let effectiveEndDay = rawEndDay >= startDay ? rawEndDay : startDay;

  if (effectiveEndDay === startDay && parsedStart && parsedEnd && eMin < sMin) {
    effectiveEndDay = addOneDayKey(startDay);
  }

  if (dayKey < startDay || dayKey > effectiveEndDay) return null;

  const clipStart = dayKey === startDay ? sMin : 0;
  const clipEnd = dayKey === effectiveEndDay ? eMin : 1440;
  if (clipEnd <= clipStart) return null;

  const startLabel = parsedStart ? parsedStart.label : "00:00";
  const endLabel = parsedEnd ? parsedEnd.label : "24:00";

  return {
    kind: "timed",
    log,
    startMin: clipStart,
    endMin: clipEnd,
    timeLabel: `${startLabel}-${endLabel}`,
  };
}

/** Calcula leftPct y widthPct dentro de la ventana horaria [startHour, endHour]. */
export function computeBarGeometry(
  startMin: number,
  endMin: number,
  startHour: number,
  endHour: number,
): { leftPct: number; widthPct: number } | null {
  const windowStart = startHour * 60;
  const windowEnd = endHour * 60;
  const total = windowEnd - windowStart;
  if (total <= 0) return null;

  const visStart = Math.max(startMin, windowStart);
  const visEnd = Math.min(endMin, windowEnd);
  if (visEnd <= visStart) return null;

  return {
    leftPct: ((visStart - windowStart) / total) * 100,
    widthPct: ((visEnd - visStart) / total) * 100,
  };
}

/** Asigna subfilas a intervalos horarios; los contiguos (fin == inicio) comparten subfila. */
export function assignLanes(items: Array<{ startMin: number; endMin: number }>): {
  lanes: number[];
  laneCount: number;
} {
  if (items.length === 0) return { lanes: [], laneCount: 1 };

  const order = items
    .map((item, idx) => ({ item, idx }))
    .sort((a, b) => a.item.startMin - b.item.startMin || a.item.endMin - b.item.endMin);

  const laneEnds: number[] = [];
  const lanes = new Array<number>(items.length).fill(0);

  for (const { item, idx } of order) {
    let assigned = laneEnds.findIndex((endMin) => endMin <= item.startMin);
    if (assigned === -1) {
      assigned = laneEnds.length;
      laneEnds.push(item.endMin);
    } else {
      laneEnds[assigned] = item.endMin;
    }
    lanes[idx] = assigned;
  }

  return { lanes, laneCount: Math.max(1, laneEnds.length) };
}

function memberDisplayName(member: DayTimelineMember): string {
  return `${member.firstName ?? ""} ${member.lastName ?? ""}`.trim() || "Sin nombre";
}

function isMemberActive(member: DayTimelineMember): boolean {
  if (member.relationIsActive !== undefined) return member.relationIsActive;
  return member.isActive ?? true;
}

function formatLogAmount(log: DayTimelineLog): string | null {
  const raw = log.netAmount ?? log.grossAmount ?? log.amount;
  if (typeof raw !== "number" || !Number.isFinite(raw)) return null;
  return formatCurrency(raw);
}

function capitalize(text: string): string {
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : text;
}

export function DayTimeline({
  date,
  members,
  logs,
  viewer,
  selectedMemberId = "all",
  orderedMemberIds,
  startHour,
  endHour,
  now,
  onDateChange,
  onEventClick,
  onSlotClick,
  worklogDefinitions,
  className,
}: DayTimelineProps) {
  const [liveNow, setLiveNow] = useState<Date>(() => now ?? new Date());
  const [hoursRange, setHoursRange] = useState<CalendarHoursRange>(() => getCalendarHoursPreference());
  const effectiveStartHour = startHour ?? hoursRange.start;
  const effectiveEndHour = endHour ?? hoursRange.end;

  const handleHoursChange = (next: CalendarHoursRange) => {
    setHoursRange(next);
    setCalendarHoursPreference(next);
  };

  useEffect(() => {
    if (now) return;
    const interval = setInterval(() => setLiveNow(new Date()), 60_000);
    return () => clearInterval(interval);
  }, [now]);

  const effectiveNow = now ?? liveNow;
  const dayKey = format(date, "yyyy-MM-dd");
  const isToday = dayKey === format(effectiveNow, "yyyy-MM-dd");
  const showAmounts = canSeeAmounts(viewer);

  const hours = useMemo(() => {
    const list: number[] = [];
    for (let h = effectiveStartHour; h < effectiveEndHour; h += 1) {
      list.push(h);
    }
    return list;
  }, [effectiveStartHour, effectiveEndHour]);

  const resolvedOrderedIds = useMemo(
    () => orderedMemberIds ?? members.map((m) => m.id).sort(),
    [orderedMemberIds, members],
  );

  const classifiedByUser = useMemo(() => {
    const map = new Map<
      string,
      {
        allDay: DayTimelineLog[];
        timed: Array<{ log: DayTimelineLog; startMin: number; endMin: number; timeLabel: string }>;
      }
    >();

    for (const log of logs) {
      const classified = classifyLogForDay(log, dayKey);
      if (!classified) continue;

      let bucket = map.get(log.userId);
      if (!bucket) {
        bucket = { allDay: [], timed: [] };
        map.set(log.userId, bucket);
      }

      if (classified.kind === "all-day") {
        bucket.allDay.push(classified.log);
      } else {
        bucket.timed.push({
          log: classified.log,
          startMin: classified.startMin,
          endMin: classified.endMin,
          timeLabel: classified.timeLabel,
        });
      }
    }

    return map;
  }, [logs, dayKey]);

  // R-TUR-31: miembros activos y los inactivos que tengan turno ese dia
  const visibleMembers = useMemo(() => {
    return members.filter((m) => {
      if (selectedMemberId && selectedMemberId !== "all" && m.id !== selectedMemberId) {
        return false;
      }
      if (isMemberActive(m)) return true;
      const bucket = classifiedByUser.get(m.id);
      return Boolean(bucket && (bucket.allDay.length > 0 || bucket.timed.length > 0));
    });
  }, [members, selectedMemberId, classifiedByUser]);

  const nowLeftPct = useMemo(() => {
    if (!isToday) return null;
    const nowMin = effectiveNow.getHours() * 60 + effectiveNow.getMinutes();
    const windowStart = effectiveStartHour * 60;
    const windowEnd = effectiveEndHour * 60;
    if (nowMin < windowStart || nowMin > windowEnd || windowEnd <= windowStart) return null;
    return ((nowMin - windowStart) / (windowEnd - windowStart)) * 100;
  }, [isToday, effectiveNow, effectiveStartHour, effectiveEndHour]);

  const gridMinWidth = `calc(${MONITOR_COL_VAR} + ${hours.length * HOUR_COL_MIN_WIDTH}px)`;
  const formattedDayTitle = capitalize(format(date, "EEEE, d 'de' MMMM 'de' yyyy", { locale: es }));

  return (
    <div className={cn("flex h-full min-h-0 min-w-0 flex-col", className)}>
      {onDateChange && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-label="Día anterior"
              onClick={() => onDateChange(subDays(startOfDay(date), 1))}
            >
              <ChevronLeft className="h-4 w-4" />
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-label="Día siguiente"
              onClick={() => onDateChange(addDays(startOfDay(date), 1))}
            >
              <ChevronRight className="h-4 w-4" />
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => onDateChange(startOfDay(effectiveNow))}
            >
              Hoy
            </Button>
          </div>
          <CalendarDatePicker
            date={date}
            label={formattedDayTitle}
            onSelectDate={(selected) => onDateChange(startOfDay(selected))}
          />
          {startHour === undefined && endHour === undefined ? (
            <CalendarHoursSelector
              startHour={effectiveStartHour}
              endHour={effectiveEndHour}
              onChange={handleHoursChange}
            />
          ) : (
            <div className="hidden w-24 sm:block" aria-hidden="true" />
          )}
        </div>
      )}

      <div className="flex-1 min-h-0 min-w-0 w-full overflow-auto rounded-lg border border-slate-200 bg-white">
        <div
          style={{ minWidth: gridMinWidth }}
          className="relative [--monitor-col:2.75rem] sm:[--monitor-col:11rem]"
        >
          {/* Cabecera fija de monitores + horas */}
          <div className="sticky top-0 z-30 flex border-b border-slate-200 bg-slate-50">
            <div className="sticky left-0 z-40 flex w-[var(--monitor-col)] shrink-0 items-center justify-center border-r border-slate-200 bg-slate-50 px-0 py-2 text-xs font-semibold uppercase tracking-wide text-slate-700 sm:justify-start sm:px-3">
              <span className="sr-only sm:not-sr-only">Monitor</span>
            </div>
            <div
              className="grid flex-1"
              style={{ gridTemplateColumns: `repeat(${hours.length}, minmax(0, 1fr))` }}
            >
              {hours.map((h) => (
                <div
                  key={h}
                  className="border-r border-slate-200 px-1.5 py-2 text-center text-xs font-medium text-slate-600 last:border-r-0"
                >
                  {`${String(h).padStart(2, "0")}:00`}
                </div>
              ))}
            </div>
          </div>

          {visibleMembers.length === 0 ? (
            <div className="px-4 py-10 text-center text-sm text-muted-foreground">
              No hay monitores activos para mostrar.
            </div>
          ) : (
            <div className="relative divide-y divide-slate-200">
              {/* Indicador de hora actual sobre toda el area horaria */}
              {nowLeftPct !== null && (
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-y-0 right-0 z-20"
                  style={{ left: MONITOR_COL_VAR }}
                >
                  <div
                    data-testid="day-timeline-now-indicator"
                    style={{ left: `${nowLeftPct}%` }}
                    className="absolute inset-y-0 w-0.5 bg-rose-600"
                  />
                </div>
              )}
              {visibleMembers.map((member) => {
                const name = memberDisplayName(member);
                const active = isMemberActive(member);
                const color = colorForMember(member.id, resolvedOrderedIds);
                const palette = COLOR_STYLES[color];
                const bucket = classifiedByUser.get(member.id);
                const allDayLogs = bucket?.allDay ?? [];
                const timedEntries = bucket?.timed ?? [];

                const positionedBars = timedEntries
                  .map((entry) => {
                    const geometry = computeBarGeometry(entry.startMin, entry.endMin, effectiveStartHour, effectiveEndHour);
                    return geometry ? { ...entry, ...geometry } : null;
                  })
                  .filter((item): item is NonNullable<typeof item> => item !== null);

                const { lanes, laneCount } = assignLanes(positionedBars);
                const trackHeight = laneCount * LANE_HEIGHT + TRACK_PADDING_Y * 2;

                return (
                  <div key={member.id} className="flex items-stretch">
                    {/* Columna fija de monitor */}
                    <div className="sticky left-0 z-20 flex w-[var(--monitor-col)] shrink-0 flex-col items-center justify-center gap-0.5 border-r border-slate-200 bg-white px-0 py-2 sm:items-stretch sm:px-3">
                      {/* Movil: circulo con color e inicial; el nombre sale al tocarlo */}
                      <Popover>
                        <PopoverTrigger asChild>
                          <button
                            type="button"
                            aria-label={active ? name : `${name} (inactivo)`}
                            data-sensitive
                            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-400 sm:hidden"
                          >
                            <span
                              className={cn(
                                "flex h-8 w-8 items-center justify-center rounded-full text-sm font-semibold text-white",
                                palette.dot,
                                !active && "opacity-60"
                              )}
                            >
                              <span data-sensitive>{name.trim().charAt(0).toUpperCase()}</span>
                            </span>
                          </button>
                        </PopoverTrigger>
                        <PopoverContent className="w-auto max-w-[16rem] p-3" align="start">
                          <p className="text-sm font-medium text-slate-900" data-sensitive>{name}</p>
                          {!active && (
                            <span className="mt-1 inline-flex w-fit rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                              Inactivo
                            </span>
                          )}
                        </PopoverContent>
                      </Popover>
                      <div className="hidden items-center gap-2 min-w-0 sm:flex">
                        <span className={cn("h-2.5 w-2.5 shrink-0 rounded-full", palette.dot)} />
                        <span className="truncate text-sm font-medium text-slate-900" title={name} data-sensitive>
                          {name}
                        </span>
                      </div>
                      {!active && (
                        <span className="hidden w-fit rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600 sm:inline-flex">
                          Inactivo
                        </span>
                      )}
                    </div>

                    {/* Contenido del monitor: franja Todo el dia + pista horaria */}
                    <div className="flex flex-1 flex-col min-w-0">
                      {allDayLogs.length > 0 && (
                        <div
                          data-testid="day-timeline-all-day"
                          className="flex flex-wrap items-center gap-1.5 border-b border-slate-100 bg-slate-50/70 px-2 py-1.5"
                        >
                          <span className="text-[11px] font-medium text-slate-500">Todo el día</span>
                          {allDayLogs.map((log) => {
                            const label = log.description || getWorklogTypeLabel(worklogDefinitions, log.type);
                            const formattedAmount = showAmounts ? formatLogAmount(log) : null;
                            const titleParts = [name, label, "Todo el día", formattedAmount].filter(Boolean);
                            return (
                              <button
                                key={log.id}
                                type="button"
                                data-log-id={log.id}
                                data-color={color}
                                title={titleParts.join(" · ")}
                                data-sensitive
                                onClick={(e) => {
                                  e.stopPropagation();
                                  onEventClick?.(log);
                                }}
                                className={cn(
                                  "inline-flex max-w-xs items-center gap-1.5 rounded border px-2 py-0.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                                  palette.bar,
                                )}
                              >
                                <span className="truncate">{label}</span>
                                {formattedAmount && (
                                  <span className="shrink-0 font-semibold">{formattedAmount}</span>
                                )}
                              </button>
                            );
                          })}
                        </div>
                      )}

                      {/* Pista horaria */}
                      <div className="relative flex-1" style={{ height: `${trackHeight}px` }}>
                        {/* Celdas clicables por hora */}
                        <div
                          className="absolute inset-0 z-0 grid"
                          style={{ gridTemplateColumns: `repeat(${hours.length}, minmax(0, 1fr))` }}
                        >
                          {hours.map((h) => {
                            const hourLabel = `${String(h).padStart(2, "0")}:00`;
                            return (
                              <button
                                key={h}
                                type="button"
                                data-testid={`day-timeline-slot-${member.id}-${h}`}
                                aria-label={`Añadir turno para ${name} a las ${hourLabel}`}
                                data-sensitive
                                onClick={() => {
                                  const slotDate = new Date(
                                    date.getFullYear(),
                                    date.getMonth(),
                                    date.getDate(),
                                    h,
                                    0,
                                    0,
                                    0,
                                  );
                                  onSlotClick?.({ userId: member.id, date: slotDate, allDay: false });
                                }}
                                className="h-full border-r border-slate-100 transition-colors last:border-r-0 hover:bg-slate-50 focus-visible:z-10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
                              />
                            );
                          })}
                        </div>

                        {/* Barras de turnos */}
                        {positionedBars.map((bar, idx) => {
                          const lane = lanes[idx];
                          const label = bar.log.description || getWorklogTypeLabel(worklogDefinitions, bar.log.type);
                          const formattedAmount = showAmounts ? formatLogAmount(bar.log) : null;
                          const titleParts = [name, label, bar.timeLabel, formattedAmount].filter(Boolean);

                          return (
                            <button
                              key={bar.log.id}
                              type="button"
                              data-log-id={bar.log.id}
                              data-color={color}
                              data-lane={String(lane)}
                              title={titleParts.join(" · ")}
                              data-sensitive
                              style={{
                                left: `${bar.leftPct}%`,
                                width: `${bar.widthPct}%`,
                                top: `${TRACK_PADDING_Y + lane * LANE_HEIGHT}px`,
                                height: `${BAR_HEIGHT}px`,
                              }}
                              onClick={(e) => {
                                e.stopPropagation();
                                onEventClick?.(bar.log);
                              }}
                              className={cn(
                                "day-timeline-bar absolute z-10 flex items-center gap-1.5 overflow-hidden rounded border px-2 text-left text-xs shadow-xs transition-colors focus-visible:z-20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                                palette.bar,
                              )}
                            >
                              <span className="truncate font-medium">{label}</span>
                              <span className="shrink-0 text-[11px] opacity-80">{bar.timeLabel}</span>
                              {formattedAmount && (
                                <span className="ml-auto shrink-0 font-semibold">{formattedAmount}</span>
                              )}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
