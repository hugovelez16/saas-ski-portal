/**
 * Preferencias locales del navegador para los calendarios (issue #362).
 *
 * El rango horario es una preferencia global (clave `calendar_hours_preference`)
 * y la ultima vista se guarda por pagina (`calendarView:<pageKey>`).
 * Todo acceso a localStorage va protegido frente a SSR y entornos con storage bloqueado.
 */

export interface CalendarHoursRange {
  start: number;
  end: number;
}

export const CALENDAR_HOURS_KEY = "calendar_hours_preference";
export const CALENDAR_VIEW_KEY_PREFIX = "calendarView:";
export const CALENDAR_MIN_HOUR = 0;
export const CALENDAR_MAX_HOUR = 24;
export const DEFAULT_CALENDAR_HOURS: CalendarHoursRange = { start: 6, end: 22 };

export const CALENDAR_PAGE_KEYS = {
  worker: "calendar",
  manager: "manager-calendar",
  dailyReport: "daily-report",
  adminDailyReports: "admin-daily-reports",
  adminDailyReportView: "admin-daily-report-view",
} as const;

export function isValidCalendarHoursRange(value: unknown): value is CalendarHoursRange {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Record<string, unknown>;
  const { start, end } = candidate;
  if (typeof start !== "number" || typeof end !== "number") return false;
  if (!Number.isInteger(start) || !Number.isInteger(end)) return false;
  return start >= CALENDAR_MIN_HOUR && end <= CALENDAR_MAX_HOUR && start < end;
}

export function getCalendarHoursPreference(): CalendarHoursRange {
  if (typeof window === "undefined") {
    return { ...DEFAULT_CALENDAR_HOURS };
  }
  try {
    const raw = window.localStorage.getItem(CALENDAR_HOURS_KEY);
    if (!raw) return { ...DEFAULT_CALENDAR_HOURS };
    const parsed: unknown = JSON.parse(raw);
    if (!isValidCalendarHoursRange(parsed)) {
      return { ...DEFAULT_CALENDAR_HOURS };
    }
    return { start: parsed.start, end: parsed.end };
  } catch {
    return { ...DEFAULT_CALENDAR_HOURS };
  }
}

export function setCalendarHoursPreference(range: CalendarHoursRange): void {
  if (typeof window === "undefined" || !isValidCalendarHoursRange(range)) {
    return;
  }
  try {
    window.localStorage.setItem(
      CALENDAR_HOURS_KEY,
      JSON.stringify({ start: range.start, end: range.end }),
    );
  } catch {
    // Storage no disponible: se omite sin interrumpir el calendario.
  }
}

export function hourToSlotTime(hour: number): string {
  const safeHour =
    Number.isInteger(hour) && hour >= CALENDAR_MIN_HOUR && hour <= CALENDAR_MAX_HOUR
      ? hour
      : DEFAULT_CALENDAR_HOURS.start;
  return `${String(safeHour).padStart(2, "0")}:00:00`;
}

export function getCalendarViewKey(pageKey: string): string {
  return `${CALENDAR_VIEW_KEY_PREFIX}${pageKey}`;
}

function mapViewForDevice<T extends string>(view: T, mobile?: boolean): T {
  if (mobile && view === "timeGridWeek") {
    return "listWeek" as T;
  }
  return view;
}

export function resolveCalendarView<T extends string>(
  savedView: string | null | undefined,
  allowedViews: readonly T[],
  defaultView: T,
  options?: { mobile?: boolean },
): T {
  const mobile = Boolean(options?.mobile);
  const effectiveAllowed: T[] = [];
  for (const view of allowedViews) {
    const mapped = mapViewForDevice(view, mobile);
    if (!effectiveAllowed.includes(mapped)) {
      effectiveAllowed.push(mapped);
    }
  }

  const mappedDefault = mapViewForDevice(defaultView, mobile);
  const fallback =
    effectiveAllowed.length > 0 && !effectiveAllowed.includes(mappedDefault)
      ? effectiveAllowed[0]
      : mappedDefault;

  if (!savedView) {
    return fallback;
  }

  let candidate = mobile && savedView === "timeGridWeek" ? "listWeek" : savedView;
  // Migracion (#431): la lista semanal se sustituye por la mensual cuando solo esta permitida esta.
  if (
    candidate === "listWeek" &&
    !effectiveAllowed.includes("listWeek" as T) &&
    effectiveAllowed.includes("listMonth" as T)
  ) {
    candidate = "listMonth";
  }
  if (effectiveAllowed.includes(candidate as T)) {
    return candidate as T;
  }

  return fallback;
}

export function getCalendarViewPreference<T extends string>(
  pageKey: string,
  allowedViews: readonly T[],
  defaultView: T,
  options?: { mobile?: boolean },
): T {
  if (typeof window === "undefined") {
    return resolveCalendarView(null, allowedViews, defaultView, options);
  }
  try {
    const saved = window.localStorage.getItem(getCalendarViewKey(pageKey));
    return resolveCalendarView(saved, allowedViews, defaultView, options);
  } catch {
    return resolveCalendarView(null, allowedViews, defaultView, options);
  }
}

export function setCalendarViewPreference(pageKey: string, view: string): void {
  if (typeof window === "undefined" || !view) {
    return;
  }
  try {
    window.localStorage.setItem(getCalendarViewKey(pageKey), view);
  } catch {
    // Storage no disponible: se omite sin interrumpir el calendario.
  }
}
