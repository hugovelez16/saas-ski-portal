"use client";

import { useState } from "react";
import { addDays, format } from "date-fns";
import { es } from "date-fns/locale";

import type { CalendarBetaProps } from "./calendar-beta";
import { DayHeading, LogList } from "./month-view";
import { logsForDay } from "./utils";

const PAGE_DAYS = 14;

export function AgendaView({
  workLogs,
  selectedDate,
  variant,
  typeLabelOf,
  canCreate,
  onSelectLog,
  onCreate,
}: CalendarBetaProps) {
  const [dayCount, setDayCount] = useState(PAGE_DAYS);

  return (
    <div className="flex flex-col gap-3">
      {Array.from({ length: dayCount }, (_, index) => {
        const day = addDays(selectedDate, index);
        const logs = logsForDay(workLogs, day);
        return (
          <section
            key={day.getTime()}
            aria-label={format(day, "EEEE, d 'de' MMMM", { locale: es })}
            className="space-y-2"
          >
            <DayHeading date={day} onCreate={canCreate && index === 0 ? onCreate : undefined} />
            {logs.length === 0 ? (
              <p className="text-sm text-muted-foreground">Sin turnos</p>
            ) : (
              <LogList logs={logs} variant={variant} typeLabelOf={typeLabelOf} onSelectLog={onSelectLog} />
            )}
          </section>
        );
      })}
      <button
        type="button"
        onClick={() => setDayCount((count) => count + PAGE_DAYS)}
        className="min-h-11 rounded-[14px] bg-white text-sm font-medium text-slate-900 shadow-sm"
      >
        Ver más días
      </button>
    </div>
  );
}
