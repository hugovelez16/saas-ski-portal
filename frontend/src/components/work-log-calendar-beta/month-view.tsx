"use client";

import { format, isSameDay, isSameMonth } from "date-fns";
import { es } from "date-fns/locale";

import { WorkLogCard } from "@/components/work-log/work-log-card";
import { cn } from "@/lib/utils";
import type { WorkLog } from "@/lib/types";
import type { CalendarBetaProps } from "./calendar-beta";
import { buildMonthGrid, logsForDay } from "./utils";

const WEEKDAYS = ["L", "M", "X", "J", "V", "S", "D"];

export function DayButton({
  day,
  count,
  selected,
  muted = false,
  onSelect,
}: {
  day: Date;
  count: number;
  selected: boolean;
  muted?: boolean;
  onSelect: (day: Date) => void;
}) {
  const suffix = count === 0 ? "" : count === 1 ? ", 1 turno" : `, ${count} turnos`;

  return (
    <button
      type="button"
      aria-label={`${format(day, "d 'de' MMMM", { locale: es })}${suffix}`}
      aria-pressed={selected}
      onClick={() => onSelect(day)}
      className={cn(
        "flex h-11 w-full flex-col items-center justify-center rounded-lg text-sm",
        selected ? "bg-slate-900 text-slate-50" : "text-slate-900 hover:bg-slate-100",
        muted && !selected && "text-slate-400",
      )}
    >
      <span>{format(day, "d")}</span>
      <span className="flex h-1.5 items-center">
        {count > 0 && (
          <span
            data-testid="day-dot"
            className={cn("h-1.5 w-1.5 rounded-full", selected ? "bg-slate-50" : "bg-slate-900")}
          />
        )}
      </span>
    </button>
  );
}

export function DayHeading({ date, onCreate }: { date: Date; onCreate?: (date: Date) => void }) {
  const title = format(date, "EEEE, d 'de' MMMM", { locale: es });

  return (
    <div className="flex min-h-11 items-center justify-between gap-2">
      <h2 className="text-base font-semibold text-slate-900">{title.charAt(0).toUpperCase() + title.slice(1)}</h2>
      {onCreate && (
        <button
          type="button"
          onClick={() => onCreate(date)}
          className="h-11 shrink-0 rounded-lg bg-slate-900 px-3 text-sm font-medium text-slate-50"
        >
          Añadir turno
        </button>
      )}
    </div>
  );
}

export function LogList({
  logs,
  variant,
  typeLabelOf,
  onSelectLog,
}: Pick<CalendarBetaProps, "variant" | "typeLabelOf" | "onSelectLog"> & { logs: WorkLog[] }) {
  return (
    <div className="space-y-2">
      {logs.map((log) => (
        <WorkLogCard
          key={log.id}
          log={log}
          leading="time"
          variant={variant}
          typeLabel={typeLabelOf(log)}
          onSelect={onSelectLog}
        />
      ))}
    </div>
  );
}

export function MonthView({
  workLogs,
  selectedDate,
  onSelectedDateChange,
  variant,
  typeLabelOf,
  canCreate,
  onSelectLog,
  onCreate,
}: CalendarBetaProps) {
  const selectedLogs = logsForDay(workLogs, selectedDate);

  return (
    <div className="flex flex-col gap-3">
      <div className="rounded-[14px] bg-white p-2 shadow-sm">
        <div className="grid grid-cols-7 text-center text-xs text-muted-foreground" aria-hidden="true">
          {WEEKDAYS.map((weekday, index) => (
            <span key={index} className="py-1">
              {weekday}
            </span>
          ))}
        </div>
        <div className="grid grid-cols-7 gap-y-1">
          {buildMonthGrid(selectedDate).map((day) => (
            <DayButton
              key={day.getTime()}
              day={day}
              count={logsForDay(workLogs, day).length}
              selected={isSameDay(day, selectedDate)}
              muted={!isSameMonth(day, selectedDate)}
              onSelect={onSelectedDateChange}
            />
          ))}
        </div>
      </div>

      <DayHeading date={selectedDate} onCreate={canCreate ? onCreate : undefined} />
      {selectedLogs.length === 0 ? (
        <p className="rounded-[14px] bg-white p-4 text-sm text-muted-foreground shadow-sm">
          No hay turnos este día.
        </p>
      ) : (
        <LogList
          logs={selectedLogs}
          variant={variant}
          typeLabelOf={typeLabelOf}
          onSelectLog={onSelectLog}
        />
      )}
    </div>
  );
}
