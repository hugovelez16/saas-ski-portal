"use client";

import type { WorkLog } from "@/lib/types";
import { AgendaView } from "./agenda-view";
import { CalendarHeader } from "./calendar-header";
import { MonthView } from "./month-view";
import { dayKey } from "./utils";
import { WeekView } from "./week-view";

export type CalendarBetaView = "month" | "week" | "agenda";

export interface CalendarBetaProps {
  workLogs: WorkLog[];
  view: CalendarBetaView;
  onViewChange: (view: CalendarBetaView) => void;
  selectedDate: Date;
  onSelectedDateChange: (date: Date) => void;
  variant: "managed" | "autonomous";
  typeLabelOf: (log: WorkLog) => string;
  canCreate: boolean;
  onSelectLog: (log: WorkLog) => void;
  onCreate: (date: Date, startTime?: string) => void;
}

// Issue #822: calendario movil beta del trabajador.
export function CalendarBeta(props: CalendarBetaProps) {
  return (
    <div className="flex flex-col gap-3">
      <CalendarHeader
        view={props.view}
        onViewChange={props.onViewChange}
        selectedDate={props.selectedDate}
        onSelectedDateChange={props.onSelectedDateChange}
      />
      {props.view === "month" && <MonthView {...props} />}
      {props.view === "week" && <WeekView {...props} />}
      {/* La clave reinicia los dias cargados al cambiar la fecha seleccionada. */}
      {props.view === "agenda" && <AgendaView key={dayKey(props.selectedDate)} {...props} />}
    </div>
  );
}
