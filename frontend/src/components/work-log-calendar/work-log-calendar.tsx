"use client";

// Issue #247: calendario de jornadas basado en FullCalendar (paquetes MIT, serie 6.1.x).
// Los eventos llegan ya construidos (work-log-events.ts); aqui no se calculan importes.
import { useEffect, useRef } from "react";
import FullCalendar from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/daygrid";
import timeGridPlugin from "@fullcalendar/timegrid";
import listPlugin from "@fullcalendar/list";
import interactionPlugin from "@fullcalendar/interaction";
import esLocale from "@fullcalendar/core/locales/es";
import type { DateClickArg } from "@fullcalendar/interaction";
import type { DatesSetArg, EventClickArg, EventContentArg, EventInput } from "@fullcalendar/core";
import { cn } from "@/lib/utils";
import "./work-log-calendar.css";

export type WorkLogCalendarView = "timeGridDay" | "timeGridWeek" | "dayGridMonth" | "listWeek";

export interface WorkLogCalendarProps {
  events: EventInput[];
  /** Vista inicial. Por defecto dayGridMonth. */
  initialView?: WorkLogCalendarView;
  /** Vistas que aparecen en la cabecera derecha. Por defecto las cuatro. */
  views?: WorkLogCalendarView[];
  /** Recibe extendedProps.log del evento. Si no se pasa, los eventos no son clicables. */
  onEventClick?: (log: unknown) => void;
  /** Si no se pasa, no se engancha el clic en fechas. */
  onDateClick?: (info: { date: Date; allDay: boolean }) => void;
  /** end es el ultimo dia visible, inclusivo. */
  onRangeChange?: (range: { start: Date; end: Date }) => void;
  slotMinTime?: string;
  slotMaxTime?: string;
  className?: string;
}

const DEFAULT_VIEWS: WorkLogCalendarView[] = ["dayGridMonth", "timeGridWeek", "timeGridDay", "listWeek"];

const BUTTON_TEXT = {
  today: "Hoy",
  month: "Mes",
  week: "Semana",
  day: "Día",
  list: "Lista",
};

function renderEventContent(arg: EventContentArg) {
  const showTime = arg.view.type.startsWith("timeGrid") && !arg.event.allDay && Boolean(arg.timeText);
  return (
    <div className="work-log-event">
      {showTime ? <span className="work-log-event-time">{arg.timeText}</span> : null}
      <span className="work-log-event-title">{arg.event.title}</span>
    </div>
  );
}

export function WorkLogCalendarInner({
  events,
  initialView = "dayGridMonth",
  views = DEFAULT_VIEWS,
  onEventClick,
  onDateClick,
  onRangeChange,
  slotMinTime = "06:00:00",
  slotMaxTime = "22:00:00",
  className,
}: WorkLogCalendarProps) {
  // Los callbacks se guardan en ref para que FullCalendar no reenganche handlers ni dispare datesSet por cambios de identidad.
  const handlersRef = useRef({ onEventClick, onDateClick, onRangeChange });
  useEffect(() => {
    handlersRef.current = { onEventClick, onDateClick, onRangeChange };
  });

  const handleEventClick = (info: EventClickArg) => {
    info.jsEvent.preventDefault();
    handlersRef.current.onEventClick?.(info.event.extendedProps.log);
  };

  const handleDateClick = (info: DateClickArg) => {
    handlersRef.current.onDateClick?.({ date: info.date, allDay: info.allDay });
  };

  const handleDatesSet = (arg: DatesSetArg) => {
    const activeEnd = arg.view.activeEnd;
    // activeEnd es el inicio del dia siguiente al ultimo visible; se resta un dia para dar el ultimo visible.
    const lastVisible = new Date(activeEnd.getFullYear(), activeEnd.getMonth(), activeEnd.getDate() - 1);
    handlersRef.current.onRangeChange?.({ start: arg.view.activeStart, end: lastVisible });
  };

  return (
    <div className={cn("work-log-calendar", className)}>
      <FullCalendar
        plugins={[dayGridPlugin, timeGridPlugin, listPlugin, interactionPlugin]}
        locale={esLocale}
        firstDay={1}
        initialView={initialView}
        headerToolbar={{ left: "prev,next today", center: "title", right: views.join(",") }}
        buttonText={BUTTON_TEXT}
        events={events}
        height="auto"
        allDaySlot
        nowIndicator
        eventDisplay="block"
        dayMaxEvents
        editable={false}
        selectable={false}
        navLinks={false}
        slotMinTime={slotMinTime}
        slotMaxTime={slotMaxTime}
        eventContent={renderEventContent}
        eventClick={onEventClick ? handleEventClick : undefined}
        dateClick={onDateClick ? handleDateClick : undefined}
        datesSet={onRangeChange ? handleDatesSet : undefined}
      />
    </div>
  );
}

export default WorkLogCalendarInner;
