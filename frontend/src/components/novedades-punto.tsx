"use client";

// Issue #614: punto rojo que indica novedades sin ver. Sin novedades nuevas no renderiza nada.

import { useNovedades } from "@/context/NovedadesContext";
import { cn } from "@/lib/utils";

export function NovedadesPunto({ className }: { className?: string }) {
  const { hayNovedadesNuevas } = useNovedades();

  if (!hayNovedadesNuevas) {
    return null;
  }

  return (
    <span data-testid="novedades-punto" className={cn("inline-flex", className)}>
      <span className="h-2 w-2 rounded-full bg-red-500 inline-block" aria-hidden="true" />
      <span className="sr-only">hay novedades nuevas</span>
    </span>
  );
}
