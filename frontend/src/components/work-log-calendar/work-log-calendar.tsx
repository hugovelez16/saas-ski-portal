"use client";

// Issue #247: calendario de jornadas basado en FullCalendar (paquetes MIT, serie 6.1.x).
// Los eventos llegan ya construidos (work-log-events.ts); aqui no se calculan importes.
import { useEffect, useMemo, useRef, useState } from "react";
import { format } from "date-fns";
import { es } from "date-fns/locale";
import FullCalendar from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/daygrid";
import timeGridPlugin from "@fullcalendar/timegrid";
import listPlugin from "@fullcalendar/list";
import interactionPlugin from "@fullcalendar/interaction";
import esLocale from "@fullcalendar/core/locales/es";
import type { DateClickArg } from "@fullcalendar/interaction";
import type { DatesSetArg, DayCellContentArg, EventClickArg, EventContentArg, EventInput } from "@fullcalendar/core";
import { useMobileLayout } from "@/hooks/use-mobile-layout";
import {
  getCalendarHoursPreference,
  getCalendarViewPreference,
  hourToSlotTime,
  setCalendarHoursPreference,
  setCalendarViewPreference,
  type CalendarHoursRange,
} from "@/lib/calendar-preferences";
import { cn, formatCurrency } from "@/lib/utils";
import { getWorklogTypeLabel } from "@/lib/worklog-definitions";
import { CalendarDatePicker } from "./calendar-date-picker";
import { CalendarHoursSelector } from "./calendar-hours-selector";
import type { CalendarLog } from "./work-log-events";
import "./work-log-calendar.css";

export type WorkLogCalendarView = "timeGridDay" | "timeGridWeek" | "dayGridMonth" | "listWeek" | "listMonth";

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
  /** Fuerza o desactiva el modo movil; por defecto usa useMobileLayout(). */
  mobile?: boolean;
  /** Dia seleccionado en formato YYYY-MM-DD para resaltar en la cuadricula compacta movil. */
  selectedDate?: string | null;
  /** Al pasarse en modo movil, activa la cuadricula compacta del mes con puntos y seleccion de dia. */
  onDaySelect?: (date: Date) => void;
  /** Notifica cambios de vista (p. ej. dayGridMonth, listWeek, timeGridDay). */
  onViewChange?: (view: WorkLogCalendarView) => void;
  /** Muestra el importe en la vista lista. Solo debe activarse con permiso (canSeeAmounts). */
  showAmounts?: boolean;
  /** Clave de pagina para recordar la ultima vista elegida en localStorage. */
  persistenceKey?: string;
  /** Muestra el selector de fecha emergente en la barra superior. Por defecto true. */
  showDatePicker?: boolean;
  /** Muestra el selector de rango horario en vistas de rejilla horaria. Por defecto true. */
  showHoursSelector?: boolean;
  /** Muestra los botones de cambio de vista en la cabecera de FullCalendar. Con false se ocultan (movil y escritorio). Por defecto true. */
  showViewButtons?: boolean;
}

const DEFAULT_VIEWS: WorkLogCalendarView[] = ["dayGridMonth", "timeGridWeek", "timeGridDay", "listWeek"];

const BUTTON_TEXT = {
  today: "Hoy",
  month: "Mes",
  week: "Semana",
  day: "Día",
  list: "Lista",
};

const MOBILE_BUTTON_TEXT = {
  today: "Hoy",
  month: "Mes",
  week: "Semana",
  day: "Día",
  list: "Semana",
};

const MOBILE_CALENDAR_VIEWS = {
  dayGridMonth: {
    dayHeaderFormat: { weekday: "short" as const },
    titleFormat: { month: "long" as const, year: "numeric" as const },
  },
  listWeek: {
    titleFormat: { day: "numeric" as const, month: "short" as const, year: "numeric" as const },
  },
  listMonth: {
    titleFormat: { month: "long" as const, year: "numeric" as const },
  },
  timeGridDay: {
    titleFormat: { day: "numeric" as const, month: "short" as const, year: "numeric" as const },
  },
};

// Issue #336: el apilado y la no superposicion horizontal solo aplican a la semana (timeGridDay no los necesita).
const WEEK_VIEW_OPTIONS = {
  eventMaxStack: 4,
  slotEventOverlap: false,
};

const DESKTOP_CALENDAR_VIEWS = {
  timeGridWeek: WEEK_VIEW_OPTIONS,
};

const MOBILE_CALENDAR_VIEWS_WITH_WEEK = {
  ...MOBILE_CALENDAR_VIEWS,
  timeGridWeek: WEEK_VIEW_OPTIONS,
};

function toLocalDateKey(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function parseEventDay(value: EventInput["start"]): Date | null {
  if (!value) return null;
  if (value instanceof Date) {
    return new Date(value.getFullYear(), value.getMonth(), value.getDate());
  }
  if (typeof value === "string") {
    const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
    if (!match) return null;
    return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  }
  return null;
}

function getEventDayKeys(events: EventInput[]): Set<string> {
  const keys = new Set<string>();
  for (const event of events) {
    const start = parseEventDay(event.start);
    if (!start) continue;
    const end = parseEventDay(event.end);
    if (!end) {
      keys.add(toLocalDateKey(start));
      continue;
    }
    const lastDay = new Date(end.getFullYear(), end.getMonth(), end.getDate());
    // En FullCalendar los eventos allDay tienen end exclusivo.
    if (event.allDay) {
      lastDay.setDate(lastDay.getDate() - 1);
    }
    if (lastDay < start) {
      keys.add(toLocalDateKey(start));
      continue;
    }
    const cursor = new Date(start);
    let guard = 0;
    while (cursor <= lastDay && guard < 366) {
      keys.add(toLocalDateKey(cursor));
      cursor.setDate(cursor.getDate() + 1);
      guard += 1;
    }
  }
  return keys;
}

function resolveMobileViews(views: WorkLogCalendarView[]): WorkLogCalendarView[] {
  const result: WorkLogCalendarView[] = [];
  for (const view of views) {
    const mapped: WorkLogCalendarView = view === "timeGridWeek" ? "listWeek" : view;
    if (!result.includes(mapped)) {
      result.push(mapped);
    }
  }
  return result;
}

type LogAmounts = { netAmount?: number | null; grossAmount?: number | null };

function renderEventContent(arg: EventContentArg, showAmounts: boolean, isMobile: boolean) {
  if (arg.view.type === "listWeek" || arg.view.type === "listMonth") {
    const log = arg.event.extendedProps.log as (CalendarLog & LogAmounts) | undefined;
    const monitorName = arg.event.extendedProps.monitorName as string | undefined;
    const amount = log?.netAmount ?? log?.grossAmount;
    // El titulo del manager lleva el prefijo "Monitor: "; se quita para no repetir el nombre.
    const prefix = monitorName ? `${monitorName}: ` : "";
    const description = prefix && arg.event.title.startsWith(prefix) ? arg.event.title.slice(prefix.length) : arg.event.title;
    const typeText = (arg.event.extendedProps.typeLabel as string | undefined) || getWorklogTypeLabel(undefined, log?.type) || undefined;
    // Sin descripcion el titulo es la propia etiqueta del tipo: se muestra solo como tipo.
    const showTitle = description !== typeText;
    return (
      <div className="work-log-event work-log-event-list">
        {monitorName ? <span className="work-log-event-monitor" data-sensitive>{monitorName}</span> : null}
        {typeText ? <span className="work-log-event-type">{typeText}</span> : null}
        {showAmounts && typeof amount === "number" ? (
          <span className="work-log-event-amount" data-sensitive>{formatCurrency(amount)}</span>
        ) : null}
        {showTitle ? <span className="work-log-event-title" title={arg.event.title} data-sensitive>{description}</span> : null}
      </div>
    );
  }
  const showTime = arg.view.type.startsWith("timeGrid") && !arg.event.allDay && Boolean(arg.timeText);
  return (
    <div className="work-log-event">
      {showTime ? <span className="work-log-event-time">{arg.timeText}</span> : null}
      <span className="work-log-event-title" title={arg.event.title} data-sensitive>{arg.event.title}</span>
    </div>
  );
}

function capitalize(text: string): string {
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : text;
}

function formatFallbackTitle(date: Date, view: WorkLogCalendarView): string {
  if (view === "dayGridMonth") {
    return format(date, "MMMM 'de' yyyy", { locale: es });
  }
  return format(date, "d 'de' MMMM 'de' yyyy", { locale: es });
}

export function WorkLogCalendarInner({
  events,
  initialView = "dayGridMonth",
  views = DEFAULT_VIEWS,
  onEventClick,
  onDateClick,
  onRangeChange,
  slotMinTime,
  slotMaxTime,
  className,
  mobile,
  selectedDate,
  onDaySelect,
  onViewChange,
  showAmounts = false,
  persistenceKey,
  showDatePicker = true,
  showHoursSelector = true,
  showViewButtons = true,
}: WorkLogCalendarProps) {
  const hookMobile = useMobileLayout();
  const isMobile = mobile ?? hookMobile;
  const calendarRef = useRef<FullCalendar | null>(null);
  const [hoursRange, setHoursRange] = useState<CalendarHoursRange>(() => getCalendarHoursPreference());
  const effectiveSlotMinTime = slotMinTime ?? hourToSlotTime(hoursRange.start);
  const effectiveSlotMaxTime = slotMaxTime ?? hourToSlotTime(hoursRange.end);

  const handleHoursChange = (next: CalendarHoursRange) => {
    setHoursRange(next);
    setCalendarHoursPreference(next);
  };

  const effectiveViews = useMemo(
    () => (isMobile ? resolveMobileViews(views) : views),
    [isMobile, views],
  );
  const mappedDefaultView: WorkLogCalendarView =
    isMobile && initialView === "timeGridWeek" ? "listWeek" : initialView;
  const fallbackInitialView: WorkLogCalendarView =
    effectiveViews.length > 0 && !effectiveViews.includes(mappedDefaultView)
      ? effectiveViews[0]
      : mappedDefaultView;
  const effectiveInitialView: WorkLogCalendarView = persistenceKey
    ? getCalendarViewPreference(
        persistenceKey,
        effectiveViews.length > 0 ? effectiveViews : [fallbackInitialView],
        fallbackInitialView,
        { mobile: isMobile },
      )
    : fallbackInitialView;
  const [activeView, setActiveView] = useState<WorkLogCalendarView>(effectiveInitialView);
  const activeViewRef = useRef<WorkLogCalendarView>(effectiveInitialView);
  const skipNextPersistRef = useRef(false);
  const [currentDate, setCurrentDate] = useState<Date>(() => new Date());
  const [viewTitle, setViewTitle] = useState<string>("");

  useEffect(() => {
    if (isMobile && activeView === "timeGridWeek") {
      skipNextPersistRef.current = true;
      calendarRef.current?.getApi().changeView("listWeek");
      return;
    }
    if (effectiveViews.length > 0 && !effectiveViews.includes(activeView)) {
      skipNextPersistRef.current = true;
      calendarRef.current?.getApi().changeView(effectiveViews[0]);
    }
  }, [isMobile, activeView, effectiveViews]);

  // Los callbacks se guardan en ref para que FullCalendar no reenganche handlers ni dispare datesSet por cambios de identidad.
  const handlersRef = useRef({ onEventClick, onDateClick, onRangeChange, onDaySelect, onViewChange });
  useEffect(() => {
    handlersRef.current = { onEventClick, onDateClick, onRangeChange, onDaySelect, onViewChange };
  });

  const handleEventClick = (info: EventClickArg) => {
    info.jsEvent.preventDefault();
    handlersRef.current.onEventClick?.(info.event.extendedProps.log);
  };

  const handleDateClick = (info: DateClickArg) => {
    handlersRef.current.onDateClick?.({ date: info.date, allDay: info.allDay });
  };

  const handleDatesSet = (arg: DatesSetArg) => {
    const viewType = arg.view.type as WorkLogCalendarView;
    const previousView = activeViewRef.current;
    activeViewRef.current = viewType;
    setActiveView(viewType);
    if (skipNextPersistRef.current) {
      skipNextPersistRef.current = false;
    } else if (persistenceKey && viewType !== previousView) {
      setCalendarViewPreference(persistenceKey, viewType);
    }
    const apiDate = calendarRef.current?.getApi().getDate() ?? arg.view.currentStart;
    setCurrentDate(apiDate);
    setViewTitle(arg.view.title);
    handlersRef.current.onViewChange?.(viewType);
    const activeEnd = arg.view.activeEnd;
    // activeEnd es el inicio del dia siguiente al ultimo visible; se resta un dia para dar el ultimo visible.
    const lastVisible = new Date(activeEnd.getFullYear(), activeEnd.getMonth(), activeEnd.getDate() - 1);
    handlersRef.current.onRangeChange?.({ start: arg.view.activeStart, end: lastVisible });
  };

  const handleSelectDate = (date: Date) => {
    calendarRef.current?.getApi().gotoDate(date);
    setCurrentDate(date);
    handlersRef.current.onDaySelect?.(date);
  };

  const compactMonth = isMobile && Boolean(onDaySelect) && activeView === "dayGridMonth";
  const eventDayKeys = useMemo(
    () => (compactMonth ? getEventDayKeys(events) : new Set<string>()),
    [compactMonth, events],
  );

  const renderMobileDayCell = (arg: DayCellContentArg) => {
    const dateKey = toLocalDateKey(arg.date);
    const isSelected = selectedDate === dateKey;
    const hasEvents = eventDayKeys.has(dateKey);

    const triggerSelect = (e: React.SyntheticEvent) => {
      e.preventDefault();
      e.stopPropagation();
      handlersRef.current.onDaySelect?.(arg.date);
    };

    return (
      <span
        role="button"
        tabIndex={0}
        aria-pressed={isSelected}
        aria-label={`${arg.dayNumberText}${hasEvents ? ", con turnos" : ""}`}
        className="work-log-mobile-day-btn"
        onClick={triggerSelect}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            triggerSelect(e);
          }
        }}
      >
        <span className="work-log-day-number">{arg.dayNumberText}</span>
        {hasEvents ? (
          <span className="work-log-day-dot" aria-hidden="true" />
        ) : (
          <span className="work-log-day-dot-placeholder" aria-hidden="true" />
        )}
      </span>
    );
  };

  const toolbarCenter = showDatePicker ? "" : "title";
  const headerToolbar = !showViewButtons
    ? { left: "prev,next today", center: toolbarCenter, right: "" }
    : isMobile
    ? {
        left: "prev,next",
        center: toolbarCenter,
        right: effectiveViews.length > 0 ? `today ${effectiveViews.join(",")}` : "today",
      }
    : { left: "prev,next today", center: toolbarCenter, right: views.join(",") };

  const calendarHeight =
    compactMonth ||
    (isMobile && Boolean(onDaySelect) && (activeView === "listWeek" || activeView === "listMonth"))
      ? "auto"
      : "100%";

  const showHoursControls =
    showHoursSelector &&
    !slotMinTime &&
    !slotMaxTime &&
    (activeView === "timeGridDay" || activeView === "timeGridWeek");

  const displayTitle = capitalize(viewTitle || formatFallbackTitle(currentDate, activeView));

  return (
    <div
      className={cn(
        "work-log-calendar",
        isMobile && "work-log-calendar--mobile",
        compactMonth && "work-log-calendar--compact-month",
        className,
      )}
    >
      {(showDatePicker || showHoursControls) && (
        <div className="work-log-calendar-controls mb-2 flex flex-wrap items-center justify-between gap-2">
          {showDatePicker ? (
            <CalendarDatePicker
              date={currentDate}
              label={displayTitle}
              onSelectDate={handleSelectDate}
              mobile={isMobile}
            />
          ) : (
            <span />
          )}
          {showHoursControls ? (
            <CalendarHoursSelector
              startHour={hoursRange.start}
              endHour={hoursRange.end}
              onChange={handleHoursChange}
              mobile={isMobile}
            />
          ) : null}
        </div>
      )}
      <div className="work-log-calendar-body">
        <FullCalendar
          ref={calendarRef}
          plugins={[dayGridPlugin, timeGridPlugin, listPlugin, interactionPlugin]}
          locale={esLocale}
          firstDay={1}
          initialView={effectiveInitialView}
          views={isMobile ? MOBILE_CALENDAR_VIEWS_WITH_WEEK : DESKTOP_CALENDAR_VIEWS}
          headerToolbar={headerToolbar}
          buttonText={isMobile ? MOBILE_BUTTON_TEXT : BUTTON_TEXT}
          events={events}
          height={calendarHeight}
          allDaySlot
          nowIndicator
          eventDisplay="block"
          dayMaxEvents={3}
          moreLinkContent={(arg) => `+${arg.num} más`}
          editable={false}
          selectable={false}
          navLinks={false}
          slotMinTime={effectiveSlotMinTime}
          slotMaxTime={effectiveSlotMaxTime}
          dayCellContent={compactMonth ? renderMobileDayCell : undefined}
          eventContent={(arg) => renderEventContent(arg, showAmounts, isMobile)}
          eventClick={onEventClick ? handleEventClick : undefined}
          dateClick={compactMonth ? undefined : onDateClick ? handleDateClick : undefined}
          datesSet={handleDatesSet}
        />
      </div>
    </div>
  );
}

export default WorkLogCalendarInner;
