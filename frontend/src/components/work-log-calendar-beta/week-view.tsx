"use client";

import { isSameDay } from "date-fns";

import { getCalendarHoursPreference } from "@/lib/calendar-preferences";
import type { CalendarBetaProps } from "./calendar-beta";
import { DayButton, DayHeading } from "./month-view";
import { buildWeek, layoutTimeline, logsForDay, timelineRange } from "./utils";

const HOUR_HEIGHT = 64;
const MIN_BLOCK_HEIGHT = 44;
// Ancho de la columna de horas, en px.
const GUTTER = 48;

const hourLabel = (hour: number): string => `${String(hour).padStart(2, "0")}:00`;

export function WeekView({
  workLogs,
  selectedDate,
  onSelectedDateChange,
  typeLabelOf,
  canCreate,
  onSelectLog,
  onCreate,
}: CalendarBetaProps) {
  const dayLogs = logsForDay(workLogs, selectedDate);
  const allDayLogs = dayLogs.filter((log) => !log.startTime);
  const range = timelineRange(dayLogs, getCalendarHoursPreference());
  const hours = Array.from({ length: range.end - range.start }, (_, index) => range.start + index);

  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-7 rounded-[14px] bg-white p-2 shadow-sm">
        {buildWeek(selectedDate).map((day) => (
          <DayButton
            key={day.getTime()}
            day={day}
            count={logsForDay(workLogs, day).length}
            selected={isSameDay(day, selectedDate)}
            onSelect={onSelectedDateChange}
          />
        ))}
      </div>

      <DayHeading date={selectedDate} onCreate={canCreate ? onCreate : undefined} />

      {allDayLogs.map((log) => (
        <button
          key={log.id}
          type="button"
          onClick={() => onSelectLog(log)}
          className="min-h-11 rounded-[14px] bg-white px-3 text-left text-sm font-semibold text-slate-900 shadow-sm"
        >
          {typeLabelOf(log)}
        </button>
      ))}

      <div role="region" aria-label="Línea de tiempo" className="rounded-[14px] bg-white p-2 shadow-sm">
        <div className="relative" style={{ height: hours.length * HOUR_HEIGHT }}>
          {hours.map((hour, index) => (
            <div
              key={hour}
              className="absolute inset-x-0 flex border-t border-slate-100"
              style={{ top: index * HOUR_HEIGHT, height: HOUR_HEIGHT }}
            >
              <span className="shrink-0 pt-1 text-[11px] text-muted-foreground" style={{ width: GUTTER }}>
                {hourLabel(hour)}
              </span>
              {canCreate && (
                <button
                  type="button"
                  aria-label={`Añadir turno a las ${hourLabel(hour)}`}
                  onClick={() => onCreate(selectedDate, hourLabel(hour))}
                  className="flex-1 hover:bg-slate-50"
                />
              )}
            </div>
          ))}

          {layoutTimeline(dayLogs).map(({ log, startMin, endMin, lane, lanes }) => (
            <button
              key={log.id}
              type="button"
              onClick={() => onSelectLog(log)}
              className="absolute overflow-hidden rounded-lg border border-white bg-slate-900 px-2 py-1 text-left text-xs text-slate-50"
              style={{
                top: ((startMin - range.start * 60) / 60) * HOUR_HEIGHT,
                height: Math.max(((endMin - startMin) / 60) * HOUR_HEIGHT, MIN_BLOCK_HEIGHT),
                left: `calc(${GUTTER}px + (100% - ${GUTTER}px) * ${lane / lanes})`,
                width: `calc((100% - ${GUTTER}px) / ${lanes})`,
              }}
            >
              <span className="block font-semibold">
                {[log.startTime, log.endTime]
                  .filter(Boolean)
                  .map((time) => time!.slice(0, 5))
                  .join(" - ")}
              </span>
              <span className="block truncate">{typeLabelOf(log)}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
