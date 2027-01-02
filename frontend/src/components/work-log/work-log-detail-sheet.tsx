"use client";

import { format, parseISO } from "date-fns";
import { Button } from "@/components/ui/button";
import {
    Sheet,
    SheetContent,
    SheetDescription,
    SheetHeader,
    SheetTitle,
} from "@/components/ui/sheet";
import { usePermissions } from "@/hooks/use-permissions";
import { formatCurrency } from "@/lib/utils";
import type { Company, WorkLog } from "@/lib/types";
import { getWorklogTypeLabel } from "@/lib/worklog-definitions";

// Issue #302: hoja inferior con el detalle de un turno para el dashboard movil.
// El importe solo se muestra en empresas autonomas. Editar y eliminar exigen callback y permiso.

export interface WorkLogDetailSheetProps {
    log: WorkLog | null;
    open: boolean;
    onOpenChange: (open: boolean) => void;
    company: Company | null;
    onEdit?: (log: WorkLog) => void;
    onDelete?: (log: WorkLog) => void;
}

const formatDate = (value: string | null | undefined): string =>
    value ? format(parseISO(value.slice(0, 10)), "dd/MM/yyyy") : "-";

// La API devuelve horas como "09:00:00"; en la UI se muestran solo HH:mm.
const formatHour = (value: string | null | undefined): string => (value ? value.slice(0, 5) : "-");

export function WorkLogDetailSheet({ log, open, onOpenChange, company, onEdit, onDelete }: WorkLogDetailSheetProps) {
    const { isManaged, canEditWorkLog } = usePermissions(company);

    if (!log) return null;

    const definition = company?.worklogDefinitions?.[log.type];
    const typeLabel = getWorklogTypeLabel(company?.worklogDefinitions, log.type);
    const isRange = definition?.unit === "days" || definition?.is_range === true || log.startDate !== log.endDate;
    const amount = Number(log.netAmount ?? log.grossAmount ?? log.amount) || 0;
    const fields: string[] = Array.isArray(definition?.fields) ? definition.fields : [];
    const activeOptions = Object.entries(log.extraData?.opciones ?? {})
        .filter(([, value]) => Boolean(value))
        .map(([key]) => key);
    const canEdit = canEditWorkLog(log);
    // Issue #548: desglose de pluses desde el snapshot (solo empresas autonomas, donde se ven importes).
    const displayLines: Array<{ label?: unknown; value?: unknown; type?: unknown }> = Array.isArray(log.calculationSnapshot?.display_lines)
        ? log.calculationSnapshot.display_lines
        : [];
    const extraLines = isManaged ? [] : displayLines.filter((line) => line?.type === "extra");
    // Issue #554: plus marcado que no se sumo al turno por no tener importe en la tarifa.
    const missingExtras: string[] = Array.isArray(log.calculationSnapshot?.missing_extras)
        ? log.calculationSnapshot.missing_extras
        : [];

    return (
        <Sheet open={open} onOpenChange={onOpenChange}>
            <SheetContent side="bottom" className="max-h-[calc(100dvh-2rem)] overflow-y-auto overscroll-contain rounded-t-[14px] [&>button]:right-2 [&>button]:top-2 [&>button]:flex [&>button]:h-11 [&>button]:w-11 [&>button]:items-center [&>button]:justify-center">
                <SheetHeader className="text-left">
                    <SheetTitle>{typeLabel}</SheetTitle>
                    <SheetDescription>Detalle del turno</SheetDescription>
                </SheetHeader>

                <div className="mt-4 grid gap-4 text-sm">
                    <div className="grid grid-cols-2 gap-3 rounded-lg border bg-slate-50 p-3">
                        <div className="min-w-0">
                            <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Empresa</h4>
                            <p data-sensitive className="truncate font-medium">{company?.name || "-"}</p>
                        </div>
                        <div className="min-w-0">
                            <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Fecha</h4>
                            <p className="font-medium">
                                {isRange ? `${formatDate(log.startDate)} - ${formatDate(log.endDate)}` : formatDate(log.startDate)}
                            </p>
                        </div>
                        <div className="min-w-0">
                            <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Horario</h4>
                            <p className="font-medium">{`${formatHour(log.startTime)} - ${formatHour(log.endTime)}`}</p>
                        </div>
                        {!isManaged && (
                            <div className="min-w-0">
                                <h4 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Importe</h4>
                                <p className="whitespace-nowrap font-medium" data-sensitive data-selectable>{formatCurrency(amount)}</p>
                            </div>
                        )}
                    </div>

                    {fields.length > 0 && (
                        <div className="space-y-2">
                            <h4 className="border-b pb-1 font-semibold">Datos del servicio</h4>
                            <div className="grid grid-cols-2 gap-3">
                                {fields.map((field) => {
                                    const value = log.extraData?.datos?.[field];
                                    return (
                                        <div key={field} className="min-w-0">
                                            <h5 className="text-xs font-medium capitalize text-muted-foreground">{field}</h5>
                                            <p className="truncate" data-sensitive>{value ? String(value) : "-"}</p>
                                        </div>
                                    );
                                })}
                            </div>
                        </div>
                    )}

                    {activeOptions.length > 0 && (
                        <div className="space-y-2">
                            <h4 className="border-b pb-1 font-semibold">Pluses activos</h4>
                            <div className="flex flex-wrap gap-2">
                                {activeOptions.map((option) => (
                                    <span key={option} className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium capitalize text-slate-700">
                                        {option}
                                    </span>
                                ))}
                            </div>
                        </div>
                    )}

                    {extraLines.length > 0 && (
                        <div className="space-y-2">
                            <h4 className="border-b pb-1 font-semibold">Desglose de pluses</h4>
                            <ul className="space-y-1">
                                {extraLines.map((line, index) => (
                                    <li key={`${String(line.label)}-${index}`} className="flex items-baseline justify-between gap-3">
                                        <span className="min-w-0 break-words">{String(line.label ?? "")}</span>
                                        <span className="whitespace-nowrap font-medium" data-sensitive data-selectable>
                                            {formatCurrency(Number(line.value) || 0)}
                                        </span>
                                    </li>
                                ))}
                            </ul>
                        </div>
                    )}

                    {missingExtras.length > 0 && (
                        <div className="space-y-1">
                            {missingExtras.map((extra) => (
                                <p key={extra} className="text-xs text-amber-700">
                                    {`El plus ${extra} no tiene importe en la tarifa y no se ha sumado al turno`}
                                </p>
                            ))}
                        </div>
                    )}

                    {log.description && (
                        <div className="space-y-1">
                            <h5 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Descripción</h5>
                            <p className="rounded border bg-slate-50 p-3" data-sensitive>{log.description}</p>
                        </div>
                    )}
                </div>

                {canEdit && (onEdit || onDelete) && (
                    <div className="mt-6 flex gap-3">
                        {onEdit && (
                            <Button type="button" variant="outline" className="min-h-11 flex-1" onClick={() => onEdit(log)}>
                                Editar
                            </Button>
                        )}
                        {onDelete && (
                            <Button type="button" variant="destructive" className="min-h-11 flex-1" onClick={() => onDelete(log)}>
                                Eliminar
                            </Button>
                        )}
                    </div>
                )}
            </SheetContent>
        </Sheet>
    );
}
