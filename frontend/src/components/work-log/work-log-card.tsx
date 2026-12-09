"use client";

import { format, parse } from "date-fns";
import { es } from "date-fns/locale";
import { cn, formatCurrency } from "@/lib/utils";
import { getWorkLogStatus, type WorkLogStatus } from "@/lib/work-log-status";
import type { WorkLog } from "@/lib/types";

// Issue #302: tarjeta de turno para el dashboard movil. Es un boton de al menos 64 px de alto.

export interface WorkLogCardProps {
    log: WorkLog;
    variant: "managed" | "autonomous";
    leading: "time" | "date";
    typeLabel: string;
    now?: Date;
    onSelect: (log: WorkLog) => void;
}

const CHIP_CLASSES: Record<string, string> = {
    emerald: "bg-emerald-100 text-emerald-800",
    amber: "bg-amber-100 text-amber-800",
    indigo: "bg-indigo-100 text-indigo-800",
};

const TILE_CLASSES: Record<WorkLogStatus, string> = {
    live: "bg-emerald-100 text-emerald-800",
    next: "bg-indigo-100 text-indigo-800",
    done: "bg-slate-100 text-slate-700",
};

const managedChip = (status: WorkLogStatus): { label: string; color: string } => {
    if (status === "live") return { label: "En curso", color: CHIP_CLASSES.emerald };
    if (status === "next") return { label: "Programada", color: CHIP_CLASSES.indigo };
    return { label: "Hecha", color: CHIP_CLASSES.emerald };
};

const autonomousChip = (status: WorkLogStatus): { label: string; color: string } => {
    if (status === "done") return { label: "Cobrado", color: CHIP_CLASSES.emerald };
    return { label: "Pendiente", color: CHIP_CLASSES.amber };
};

const parseStartDate = (log: WorkLog): Date => parse(log.startDate.slice(0, 10), "yyyy-MM-dd", new Date());

// La API devuelve horas como "09:00:00"; en la UI se muestran solo HH:mm.
const formatHour = (value: string | null | undefined): string => (value ? value.slice(0, 5) : "-");

export function WorkLogCard({ log, variant, leading, typeLabel, now, onSelect }: WorkLogCardProps) {
    const status = getWorkLogStatus(log, now ?? new Date());
    const hours = Number(log.durationHours || log.duration || 0) || 0;
    const chip = variant === "managed" ? managedChip(status) : autonomousChip(status);

    const subtitle =
        leading === "date"
            ? [hours > 0 ? `${hours} h` : null, log.description].filter(Boolean).join(" · ")
            : log.description ?? "";

    return (
        <button
            type="button"
            onClick={() => onSelect(log)}
            className="flex min-h-[64px] w-full min-w-0 items-center gap-3 rounded-[14px] bg-white p-3 text-left shadow-sm transition-colors hover:bg-slate-50 active:bg-slate-100"
        >
            {leading === "time" ? (
                <div
                    className={cn(
                        "flex h-11 w-[52px] shrink-0 flex-col items-center justify-center rounded-lg text-[11px] font-semibold leading-tight",
                        TILE_CLASSES[status],
                    )}
                >
                    <span>{formatHour(log.startTime)}</span>
                    <span>{formatHour(log.endTime)}</span>
                </div>
            ) : (
                <div className="flex h-11 w-[52px] shrink-0 flex-col items-center justify-center rounded-lg bg-slate-100 text-slate-700">
                    <span className="text-base font-bold leading-none">{format(parseStartDate(log), "dd")}</span>
                    <span className="text-[10px] font-medium leading-tight">{format(parseStartDate(log), "MMM", { locale: es })}</span>
                </div>
            )}

            <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold text-slate-900">{typeLabel}</p>
                {subtitle && <p className="truncate text-xs text-muted-foreground">{subtitle}</p>}
            </div>

            <div className="flex shrink-0 flex-col items-end gap-1">
                {variant === "autonomous" && (
                    <span className="whitespace-nowrap text-sm font-semibold text-slate-900">
                        {formatCurrency(Number(log.netAmount ?? log.grossAmount ?? log.amount) || 0)}
                    </span>
                )}
                <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-medium", chip.color)}>{chip.label}</span>
            </div>
        </button>
    );
}
