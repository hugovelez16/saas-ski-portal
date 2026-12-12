"use client";

import { useState } from "react";
import { es } from "date-fns/locale";
import { Calendar as CalendarIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

export interface CalendarDatePickerProps {
  date: Date;
  label: string;
  onSelectDate: (date: Date) => void;
  mobile?: boolean;
  className?: string;
}

export function CalendarDatePicker({
  date,
  label,
  onSelectDate,
  mobile = false,
  className,
}: CalendarDatePickerProps) {
  const [open, setOpen] = useState(false);
  const [month, setMonth] = useState<Date>(() => date);

  const handleOpenChange = (nextOpen: boolean) => {
    if (nextOpen) {
      setMonth(date);
    }
    setOpen(nextOpen);
  };

  return (
    <Popover open={open} onOpenChange={handleOpenChange}>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="outline"
          size={mobile ? "default" : "sm"}
          aria-label={`Seleccionar fecha: ${label}`}
          className={cn(
            "justify-start gap-2 font-medium text-slate-900",
            mobile ? "min-h-11 px-3 text-sm" : "h-9 px-3 text-sm",
            className,
          )}
        >
          <CalendarIcon className="h-4 w-4 shrink-0 text-slate-600" aria-hidden="true" />
          <span className="truncate">{label}</span>
        </Button>
      </PopoverTrigger>
      <PopoverContent data-testid="calendar-date-picker-popover" className="w-auto p-0" align="center">
        <Calendar
          mode="single"
          locale={es}
          weekStartsOn={1}
          selected={date}
          month={month}
          onMonthChange={setMonth}
          initialFocus
          onSelect={(day) => {
            if (!day) return;
            onSelectDate(day);
            setOpen(false);
          }}
        />
      </PopoverContent>
    </Popover>
  );
}
