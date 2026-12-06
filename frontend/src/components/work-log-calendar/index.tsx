"use client";

// Punto de entrada unico del calendario de jornadas (issue #247).
// Carga FullCalendar solo en cliente para no inflar el bundle del servidor.
import dynamic from "next/dynamic";

export const WorkLogCalendar = dynamic(() => import("./work-log-calendar"), {
  ssr: false,
  loading: () => (
    <div className="flex h-64 items-center justify-center text-sm text-muted-foreground">
      Cargando calendario...
    </div>
  ),
});

export type { WorkLogCalendarProps, WorkLogCalendarView } from "./work-log-calendar";
export * from "./work-log-events";
export * from "./work-log-visibility";
export * from "./monitor-colors";
