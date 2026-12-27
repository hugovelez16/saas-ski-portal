"use client";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { QuietHours } from "@/lib/api/push";

// Bloque compartido de horas de silencio y fila de interruptor para las preferencias push del usuario
// (PushPreferences) y las de avisos de plataforma del administrador (AdminNotificationPreferences).

export const ZONAS_HORARIAS = ["Europe/Madrid", "Atlantic/Canary", "Europe/Lisbon", "Europe/London", "UTC"];
export const ZONA_POR_DEFECTO = "Europe/Madrid";

export type Silencio = { ok: true; quietHours: QuietHours | null } | { ok: false; mensaje: string };

export function silencioDesde(borrador: { inicio: string; fin: string; zona: string }): Silencio {
  const { inicio, fin, zona } = borrador;
  if (!inicio && !fin) return { ok: true, quietHours: null };
  if (!inicio || !fin) {
    return { ok: false, mensaje: "Indica el inicio y el fin de silencio, o deja ambos vacíos." };
  }
  if (inicio === fin) {
    return { ok: false, mensaje: "El inicio y el fin de silencio no pueden coincidir." };
  }
  return { ok: true, quietHours: { start: inicio, end: fin, timezone: zona } };
}

interface FilaInterruptorProps {
  id: string;
  etiqueta: string;
  descripcion: string;
  checked: boolean;
  disabled?: boolean;
  onCheckedChange: (valor: boolean) => void;
}

export function FilaInterruptor({ id, etiqueta, descripcion, checked, disabled, onCheckedChange }: FilaInterruptorProps) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0 space-y-0.5">
        <Label htmlFor={id} className="text-sm font-medium">
          {etiqueta}
        </Label>
        <p className="text-sm text-slate-500">{descripcion}</p>
      </div>
      {/* Checkbox nativo con rol switch: el Switch de shadcn (Radix) necesita ResizeObserver, que jsdom no trae. */}
      <input
        id={id}
        type="checkbox"
        role="switch"
        checked={checked}
        disabled={disabled}
        onChange={(evento) => onCheckedChange(evento.target.checked)}
        className="mt-1 h-5 w-5 shrink-0 cursor-pointer accent-indigo-600 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2"
      />
    </div>
  );
}

interface QuietHoursFieldsetProps {
  idPrefix: string;
  descripcion: string;
  inicio: string;
  fin: string;
  zona: string;
  puedeQuitar: boolean;
  guardando: boolean;
  onCambiar: (campo: "inicio" | "fin" | "zona", valor: string) => void;
  onQuitar: () => void;
}

export function QuietHoursFieldset({
  idPrefix,
  descripcion,
  inicio,
  fin,
  zona,
  puedeQuitar,
  guardando,
  onCambiar,
  onQuitar,
}: QuietHoursFieldsetProps) {
  return (
    <fieldset className="min-w-0 space-y-3 border-t border-slate-200 pt-4">
      <legend className="text-sm font-medium text-slate-900">Horas de silencio</legend>
      <p className="text-sm text-slate-500">{descripcion}</p>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <div className="min-w-0 space-y-1">
          <Label htmlFor={`${idPrefix}-inicio`}>Inicio de silencio</Label>
          <Input
            id={`${idPrefix}-inicio`}
            type="time"
            value={inicio}
            onChange={(evento) => onCambiar("inicio", evento.target.value)}
          />
        </div>
        <div className="min-w-0 space-y-1">
          <Label htmlFor={`${idPrefix}-fin`}>Fin de silencio</Label>
          <Input
            id={`${idPrefix}-fin`}
            type="time"
            value={fin}
            onChange={(evento) => onCambiar("fin", evento.target.value)}
          />
        </div>
        <div className="min-w-0 space-y-1">
          <Label htmlFor={`${idPrefix}-zona`}>Zona horaria</Label>
          <select
            id={`${idPrefix}-zona`}
            value={zona}
            onChange={(evento) => onCambiar("zona", evento.target.value)}
            className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
          >
            {ZONAS_HORARIAS.map((zonaHoraria) => (
              <option key={zonaHoraria} value={zonaHoraria}>
                {zonaHoraria}
              </option>
            ))}
          </select>
        </div>
      </div>
      {puedeQuitar && (
        <div>
          <Button type="button" variant="outline" onClick={onQuitar} disabled={guardando} className="min-h-11">
            Quitar horas de silencio
          </Button>
        </div>
      )}
    </fieldset>
  );
}
