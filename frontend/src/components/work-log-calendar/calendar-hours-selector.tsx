"use client";

import { useId } from "react";
import {
  CALENDAR_MAX_HOUR,
  CALENDAR_MIN_HOUR,
  isValidCalendarHoursRange,
  type CalendarHoursRange,
} from "@/lib/calendar-preferences";
import { cn } from "@/lib/utils";

export interface CalendarHoursSelectorProps {
  startHour: number;
  endHour: number;
  onChange: (range: CalendarHoursRange) => void;
  mobile?: boolean;
  className?: string;
}

const START_HOURS = Array.from(
  { length: CALENDAR_MAX_HOUR - CALENDAR_MIN_HOUR },
  (_, i) => CALENDAR_MIN_HOUR + i,
);

const END_HOURS = Array.from(
  { length: CALENDAR_MAX_HOUR - CALENDAR_MIN_HOUR },
  (_, i) => CALENDAR_MIN_HOUR + 1 + i,
);

function formatHourOption(hour: number): string {
  return `${String(hour).padStart(2, "0")}:00`;
}

export function CalendarHoursSelector({
  startHour,
  endHour,
  onChange,
  mobile = false,
  className,
}: CalendarHoursSelectorProps) {
  const startId = useId();
  const endId = useId();

  const selectClassName = cn(
    "rounded-md border border-input bg-background px-2 font-medium text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
    mobile ? "min-h-11 text-sm" : "h-9 text-xs",
  );

  const handleStartChange = (value: string) => {
    const nextStart = Number(value);
    const nextRange = { start: nextStart, end: endHour };
    if (isValidCalendarHoursRange(nextRange)) {
      onChange(nextRange);
    }
  };

  const handleEndChange = (value: string) => {
    const nextEnd = Number(value);
    const nextRange = { start: startHour, end: nextEnd };
    if (isValidCalendarHoursRange(nextRange)) {
      onChange(nextRange);
    }
  };

  return (
    <div className={cn("flex flex-wrap items-center gap-2", className)}>
      <div className="flex items-center gap-1.5">
        <label htmlFor={startId} className="text-xs font-medium text-muted-foreground">
          Desde
        </label>
        <select
          id={startId}
          aria-label="Desde"
          value={startHour}
          onChange={(e) => handleStartChange(e.target.value)}
          className={selectClassName}
        >
          {START_HOURS.map((h) => (
            <option key={h} value={h} disabled={h >= endHour}>
              {formatHourOption(h)}
            </option>
          ))}
        </select>
      </div>
      <div className="flex items-center gap-1.5">
        <label htmlFor={endId} className="text-xs font-medium text-muted-foreground">
          Hasta
        </label>
        <select
          id={endId}
          aria-label="Hasta"
          value={endHour}
          onChange={(e) => handleEndChange(e.target.value)}
          className={selectClassName}
        >
          {END_HOURS.map((h) => (
            <option key={h} value={h} disabled={h <= startHour}>
              {formatHourOption(h)}
            </option>
          ))}
        </select>
      </div>
    </div>
  );
}
