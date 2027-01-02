"use client";

import { useState } from "react";
import { addDays, addMonths, format, setHours, setMonth, setYear, startOfDay } from "date-fns";
import { es } from "date-fns/locale";
import { ChevronLeft, ChevronRight } from "lucide-react";

import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";
import type { CalendarBetaView } from "./calendar-beta";

const VIEWS: { value: CalendarBetaView; label: string }[] = [
  { value: "month", label: "Mes" },
  { value: "week", label: "Semana" },
  { value: "agenda", label: "Agenda" },
];

const ICON_BUTTON =
  "flex h-11 w-9 shrink-0 items-center justify-center rounded-lg text-slate-900 hover:bg-slate-100";

const atNoon = (date: Date): Date => setHours(startOfDay(date), 12);

interface CalendarHeaderProps {
  view: CalendarBetaView;
  onViewChange: (view: CalendarBetaView) => void;
  selectedDate: Date;
  onSelectedDateChange: (date: Date) => void;
}

function MonthPicker({ selectedDate, onPick }: { selectedDate: Date; onPick: (date: Date) => void }) {
  const [year, setVisibleYear] = useState(() => selectedDate.getFullYear());

  return (
    <div className="w-64 p-2">
      <div className="flex items-center justify-between">
        <button type="button" aria-label="Año anterior" className={ICON_BUTTON} onClick={() => setVisibleYear(year - 1)}>
          <ChevronLeft className="h-4 w-4" />
        </button>
        <span className="text-sm font-semibold text-slate-900">{year}</span>
        <button type="button" aria-label="Año siguiente" className={ICON_BUTTON} onClick={() => setVisibleYear(year + 1)}>
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
      <div className="grid grid-cols-3 gap-1">
        {Array.from({ length: 12 }, (_, month) => {
          const value = atNoon(setMonth(setYear(selectedDate, year), month));
          const selected = year === selectedDate.getFullYear() && month === selectedDate.getMonth();
          return (
            <button
              key={month}
              type="button"
              aria-label={format(value, "MMMM yyyy", { locale: es })}
              aria-pressed={selected}
              onClick={() => onPick(value)}
              className={cn(
                "h-11 rounded-lg text-sm capitalize",
                selected ? "bg-slate-900 text-slate-50" : "text-slate-900 hover:bg-slate-100",
              )}
            >
              {format(value, "MMM", { locale: es })}
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function CalendarHeader({ view, onViewChange, selectedDate, onSelectedDateChange }: CalendarHeaderProps) {
  const [open, setOpen] = useState(false);
  const label = format(selectedDate, view === "month" ? "MMM yyyy" : "d MMM", { locale: es });

  const move = (direction: 1 | -1) =>
    onSelectedDateChange(
      view === "month" ? addMonths(selectedDate, direction) : addDays(selectedDate, 7 * direction),
    );

  const pick = (date: Date) => {
    onSelectedDateChange(atNoon(date));
    setOpen(false);
  };

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-1">
        <div className="flex min-w-0 items-center">
          <button type="button" aria-label="Anterior" className={ICON_BUTTON} onClick={() => move(-1)}>
            <ChevronLeft className="h-4 w-4" />
          </button>
          <Popover open={open} onOpenChange={setOpen}>
            <PopoverTrigger asChild>
              <button
                type="button"
                aria-label={`Seleccionar fecha: ${label}`}
                className="h-11 whitespace-nowrap rounded-lg px-1 text-sm font-semibold text-slate-900 hover:bg-slate-100"
              >
                {label}
              </button>
            </PopoverTrigger>
            <PopoverContent align="start" className="w-auto p-0">
              {view === "month" ? (
                <MonthPicker selectedDate={selectedDate} onPick={pick} />
              ) : (
                <Calendar
                  mode="single"
                  locale={es}
                  weekStartsOn={1}
                  defaultMonth={selectedDate}
                  selected={selectedDate}
                  // Pulsar el dia ya seleccionado entrega undefined: solo se cierra.
                  onSelect={(date) => (date ? pick(date) : setOpen(false))}
                  classNames={{
                    head_cell: "w-11 rounded-md text-[0.8rem] font-normal text-muted-foreground",
                    cell: "h-11 w-11 p-0 text-center text-sm",
                    day: "h-11 w-11 rounded-md font-normal hover:bg-slate-100 aria-selected:hover:bg-slate-900",
                    day_selected: "bg-slate-900 text-slate-50",
                  }}
                />
              )}
            </PopoverContent>
          </Popover>
          <button type="button" aria-label="Siguiente" className={ICON_BUTTON} onClick={() => move(1)}>
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>

        <div role="group" aria-label="Vista" className="flex shrink-0 rounded-lg bg-slate-100 p-0.5">
          {VIEWS.map(({ value, label: viewLabel }) => (
            <button
              key={value}
              type="button"
              aria-pressed={view === value}
              onClick={() => onViewChange(value)}
              className={cn(
                "h-11 rounded-md px-2 text-xs font-medium",
                view === value ? "bg-slate-900 text-slate-50" : "text-slate-900",
              )}
            >
              {viewLabel}
            </button>
          ))}
        </div>
      </div>

      <div className="flex justify-end">
        <button
          type="button"
          onClick={() => onSelectedDateChange(new Date())}
          className="h-11 rounded-lg bg-white px-4 text-sm font-medium text-slate-900 shadow-sm hover:bg-slate-50"
        >
          Hoy
        </button>
      </div>
    </div>
  );
}
