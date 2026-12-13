import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  CALENDAR_HOURS_KEY,
  CALENDAR_VIEW_KEY_PREFIX,
  DEFAULT_CALENDAR_HOURS,
  getCalendarHoursPreference,
  getCalendarViewPreference,
  hourToSlotTime,
  resolveCalendarView,
  setCalendarHoursPreference,
  setCalendarViewPreference,
} from "@/lib/calendar-preferences";

describe("calendar-preferences", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  describe("rango horario global", () => {
    it("devuelve el rango por defecto { start: 6, end: 22 } cuando localStorage esta vacio", () => {
      expect(getCalendarHoursPreference()).toEqual(DEFAULT_CALENDAR_HOURS);
    });

    it("guarda y lee un rango horario valido en calendar_hours_preference", () => {
      setCalendarHoursPreference({ start: 8, end: 19 });
      expect(getCalendarHoursPreference()).toEqual({ start: 8, end: 19 });
      expect(localStorage.getItem(CALENDAR_HOURS_KEY)).toBe(JSON.stringify({ start: 8, end: 19 }));
    });

    it("devuelve el valor por defecto ante JSON roto, horas no enteras, fuera de rango o inicio >= fin", () => {
      localStorage.setItem(CALENDAR_HOURS_KEY, "{roto");
      expect(getCalendarHoursPreference()).toEqual(DEFAULT_CALENDAR_HOURS);

      localStorage.setItem(CALENDAR_HOURS_KEY, JSON.stringify({ start: 8.5, end: 18 }));
      expect(getCalendarHoursPreference()).toEqual(DEFAULT_CALENDAR_HOURS);

      localStorage.setItem(CALENDAR_HOURS_KEY, JSON.stringify({ start: "8", end: 18 }));
      expect(getCalendarHoursPreference()).toEqual(DEFAULT_CALENDAR_HOURS);

      localStorage.setItem(CALENDAR_HOURS_KEY, JSON.stringify({ start: -1, end: 22 }));
      expect(getCalendarHoursPreference()).toEqual(DEFAULT_CALENDAR_HOURS);

      localStorage.setItem(CALENDAR_HOURS_KEY, JSON.stringify({ start: 6, end: 25 }));
      expect(getCalendarHoursPreference()).toEqual(DEFAULT_CALENDAR_HOURS);

      localStorage.setItem(CALENDAR_HOURS_KEY, JSON.stringify({ start: 18, end: 18 }));
      expect(getCalendarHoursPreference()).toEqual(DEFAULT_CALENDAR_HOURS);

      localStorage.setItem(CALENDAR_HOURS_KEY, JSON.stringify({ start: 20, end: 8 }));
      expect(getCalendarHoursPreference()).toEqual(DEFAULT_CALENDAR_HOURS);
    });

    it("no guarda rangos invalidos en localStorage", () => {
      setCalendarHoursPreference({ start: 20, end: 10 });
      setCalendarHoursPreference({ start: 8.5, end: 18 });
      expect(localStorage.getItem(CALENDAR_HOURS_KEY)).toBeNull();
    });

    it("formatea horas enteras a formato FullCalendar HH:00:00", () => {
      expect(hourToSlotTime(0)).toBe("00:00:00");
      expect(hourToSlotTime(6)).toBe("06:00:00");
      expect(hourToSlotTime(22)).toBe("22:00:00");
      expect(hourToSlotTime(24)).toBe("24:00:00");
    });
  });

  describe("vista recordada por pagina", () => {
    const views = ["dayGridMonth", "timeGridWeek", "timeGridDay", "listWeek"] as const;

    it("guarda y lee la ultima vista por pagina bajo calendarView:<pageKey>", () => {
      setCalendarViewPreference("calendar", "timeGridDay");
      expect(localStorage.getItem(`${CALENDAR_VIEW_KEY_PREFIX}calendar`)).toBe("timeGridDay");
      expect(getCalendarViewPreference("calendar", views, "dayGridMonth")).toBe("timeGridDay");
    });

    it("devuelve la vista por defecto si la vista guardada no esta permitida en la pagina", () => {
      setCalendarViewPreference("daily-report", "dayGridMonth");
      expect(getCalendarViewPreference("daily-report", ["timeGridDay"] as const, "timeGridDay")).toBe(
        "timeGridDay",
      );
    });

    it("en movil convierte timeGridWeek en listWeek al resolver la vista", () => {
      setCalendarViewPreference("calendar", "timeGridWeek");
      expect(
        getCalendarViewPreference("calendar", views, "dayGridMonth", { mobile: true }),
      ).toBe("listWeek");
      expect(resolveCalendarView("timeGridWeek", views, "dayGridMonth", { mobile: true })).toBe(
        "listWeek",
      );
    });

    // #431 criterio 3: listWeek guardado, listWeek no permitida y listMonth si => listMonth
    it("#431: si el valor guardado es listWeek y solo esta permitida listMonth, devuelve listMonth", () => {
      const allowed = ["dayGridMonth", "timeGridWeek", "listMonth"] as const;
      expect(resolveCalendarView("listWeek", allowed, "dayGridMonth")).toBe("listMonth");
    });

    // #431 criterio 3: si listWeek y listMonth estan permitidas, listWeek se conserva
    it("#431: si listWeek y listMonth estan permitidas, conserva listWeek", () => {
      const allowed = ["dayGridMonth", "listWeek", "listMonth"] as const;
      expect(resolveCalendarView("listWeek", allowed, "dayGridMonth")).toBe("listWeek");
    });
  });

  describe("resiliencia cuando localStorage lanza", () => {
    it("no lanza excepciones y usa valores por defecto si getItem o setItem fallan", () => {
      const getItem = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
        throw new Error("blocked");
      });
      const setItem = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
        throw new Error("blocked");
      });

      expect(() => getCalendarHoursPreference()).not.toThrow();
      expect(getCalendarHoursPreference()).toEqual(DEFAULT_CALENDAR_HOURS);
      expect(() => setCalendarHoursPreference({ start: 8, end: 18 })).not.toThrow();

      expect(() =>
        getCalendarViewPreference("calendar", ["dayGridMonth", "timeGridDay"], "dayGridMonth"),
      ).not.toThrow();
      expect(
        getCalendarViewPreference("calendar", ["dayGridMonth", "timeGridDay"], "dayGridMonth"),
      ).toBe("dayGridMonth");
      expect(() => setCalendarViewPreference("calendar", "timeGridDay")).not.toThrow();

      getItem.mockRestore();
      setItem.mockRestore();
    });
  });
});
