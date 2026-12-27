"use client";

import React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, RefreshCw } from "lucide-react";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
    DialogTrigger,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useToast } from "@/hooks/use-toast";
import { formatCurrency } from "@/lib/utils";
import { getWorklogTypeLabel } from "@/lib/worklog-definitions";
import {
    applyMissingExtras,
    previewMissingExtras,
    type MissingExtrasPeriod,
    type MissingExtrasRecalculation,
} from "@/lib/api/v2/missing-extras";

/** Consultas que muestran importes de turnos: listados, resumenes, dashboard y facturacion. */
const AMOUNT_QUERY_KEYS = [
    "workLogs",
    "work-logs",
    "workLogSummary",
    "workLogsToday",
    "companyWorkLogs",
    "companyDashboardSummary",
    "companyBillingSummary",
    "daily-report",
    "work-logs-daily-manager",
];

interface MissingExtrasRecalcDialogProps {
    companyId: string;
    userId: string;
    /** Definiciones de turno de la empresa, para mostrar el tipo con su etiqueta. */
    worklogDefinitions?: Parameters<typeof getWorklogTypeLabel>[0];
}

/** Primer dia del mes actual y hoy, en formato YYYY-MM-DD (hora local). */
function defaultPeriod(): MissingExtrasPeriod {
    const now = new Date();
    const pad = (n: number) => String(n).padStart(2, "0");
    const year = now.getFullYear();
    const month = pad(now.getMonth() + 1);
    return {
        startDate: `${year}-${month}-01`,
        endDate: `${year}-${month}-${pad(now.getDate())}`,
    };
}

/** YYYY-MM-DD -> DD/MM/YYYY, sin pasar por Date para evitar desfases de zona horaria. */
function formatIsoDate(iso: string): string {
    const [year, month, day] = iso.split("-");
    return `${day}/${month}/${year}`;
}

/** Detalle de error del backend (`error.response.data.detail`), si es texto. */
function errorDetail(error: unknown): string | undefined {
    const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
    return typeof detail === "string" ? detail : undefined;
}

/**
 * Recalculo de turnos con un plus marcado sin importe en la tarifa (issue #564).
 * Cada turno conserva la tarifa con la que se guardo; solo se anade el plus que faltaba.
 */
export function MissingExtrasRecalcDialog({
    companyId,
    userId,
    worklogDefinitions,
}: MissingExtrasRecalcDialogProps) {
    const queryClient = useQueryClient();
    const { toast } = useToast();
    const idPrefix = React.useId();
    const fromId = `${idPrefix}-desde`;
    const toId = `${idPrefix}-hasta`;

    const [isOpen, setIsOpen] = React.useState(false);
    const [period, setPeriod] = React.useState<MissingExtrasPeriod>(defaultPeriod);
    const [preview, setPreview] = React.useState<MissingExtrasRecalculation | null>(null);
    // Clave del periodo de la ultima vista previa pedida. Se anula al cambiar una fecha,
    // de modo que una respuesta que llega tarde no se muestra para otro periodo.
    const requestedKeyRef = React.useRef<string | null>(null);

    const previewMutation = useMutation({
        mutationFn: (request: { key: string; period: MissingExtrasPeriod }) =>
            previewMissingExtras(companyId, userId, request.period),
        onSuccess: (data, request) => {
            if (request.key !== requestedKeyRef.current) return;
            setPreview(data);
        },
        onError: (error) => {
            toast({
                title: "No se pudo calcular la vista previa",
                description: errorDetail(error) ?? "Inténtalo de nuevo.",
                variant: "destructive",
            });
        },
    });

    const applyMutation = useMutation({
        mutationFn: (current: MissingExtrasPeriod) => applyMissingExtras(companyId, userId, current),
        onSuccess: (data) => {
            toast({ title: `Turnos recalculados: ${data.count}` });
            AMOUNT_QUERY_KEYS.forEach((key) => queryClient.invalidateQueries({ queryKey: [key] }));
            setIsOpen(false);
        },
        onError: (error) => {
            toast({
                title: "No se pudieron recalcular los turnos",
                description: errorDetail(error) ?? "Inténtalo de nuevo.",
                variant: "destructive",
            });
        },
    });

    const handleOpenChange = (next: boolean) => {
        if (next) {
            // Al abrir se parte del periodo por defecto y sin vista previa.
            setPeriod(defaultPeriod());
            setPreview(null);
            requestedKeyRef.current = null;
        }
        setIsOpen(next);
    };

    const handleDateChange = (field: keyof MissingExtrasPeriod, value: string) => {
        setPeriod((prev) => ({ ...prev, [field]: value }));
        setPreview(null);
        requestedKeyRef.current = null;
    };

    const handlePreview = () => {
        const key = `${period.startDate}|${period.endDate}`;
        requestedKeyRef.current = key;
        previewMutation.mutate({ key, period });
    };

    const handleApply = () => {
        applyMutation.mutate(period);
    };

    const canConfirm = preview !== null && preview.count > 0;

    return (
        <Dialog open={isOpen} onOpenChange={handleOpenChange}>
            <DialogTrigger asChild>
                <Button type="button" variant="outline" className="min-h-11 w-full sm:w-auto">
                    <RefreshCw className="mr-2 h-4 w-4" />
                    Recalcular turnos con pluses pendientes
                </Button>
            </DialogTrigger>
            <DialogContent dismissOutside="if-untouched" className="max-h-[90vh] max-w-[calc(100vw-2rem)] overflow-y-auto sm:max-w-[560px]">
                <DialogHeader>
                    <DialogTitle>Recalcular turnos con pluses pendientes</DialogTitle>
                    <DialogDescription>
                        Se recalculan los turnos del periodo cuyo plus marcado no tenía importe y ya lo tiene en la
                        tarifa. Cada turno conserva la tarifa con la que se guardó; solo se añade el plus que faltaba.
                    </DialogDescription>
                </DialogHeader>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div className="grid gap-1.5">
                        <Label htmlFor={fromId}>Desde</Label>
                        <Input
                            id={fromId}
                            type="date"
                            className="min-h-11"
                            value={period.startDate}
                            onChange={(event) => handleDateChange("startDate", event.target.value)}
                        />
                    </div>
                    <div className="grid gap-1.5">
                        <Label htmlFor={toId}>Hasta</Label>
                        <Input
                            id={toId}
                            type="date"
                            className="min-h-11"
                            value={period.endDate}
                            onChange={(event) => handleDateChange("endDate", event.target.value)}
                        />
                    </div>
                </div>

                <Button
                    type="button"
                    variant="secondary"
                    className="min-h-11 w-full"
                    disabled={previewMutation.isPending || !period.startDate || !period.endDate}
                    onClick={handlePreview}
                >
                    {previewMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                    Ver cambios
                </Button>

                {preview && (
                    <div className="space-y-3 text-sm">
                        {preview.count === 0 ? (
                            <p className="rounded-md border border-slate-200 bg-slate-50 p-3 text-slate-700">
                                No hay turnos que recalcular en ese periodo
                            </p>
                        ) : (
                            <ul className="max-h-72 space-y-2 overflow-y-auto pr-1">
                                {preview.items.map((item) => (
                                    <li key={item.workLogId} className="rounded-md border border-slate-200 p-3">
                                        <div className="flex flex-wrap items-baseline justify-between gap-2">
                                            <p className="font-medium text-slate-900">
                                                {getWorklogTypeLabel(worklogDefinitions, item.type)}
                                            </p>
                                            <p className="text-xs text-slate-500">
                                                {item.startDate === item.endDate
                                                    ? formatIsoDate(item.startDate)
                                                    : `${formatIsoDate(item.startDate)} - ${formatIsoDate(item.endDate)}`}
                                            </p>
                                        </div>
                                        <p className="mt-1 text-xs text-slate-600">
                                            Plus añadido: {item.extras.join(", ")}
                                        </p>
                                        <div className="mt-2 grid grid-cols-2 gap-3">
                                            <div>
                                                <p className="text-xs font-medium text-slate-500">Actual</p>
                                                <p className="font-semibold text-slate-900" data-sensitive>
                                                    {formatCurrency(item.currentNetAmount)} neto
                                                </p>
                                                <p className="text-xs text-slate-500" data-sensitive>
                                                    {formatCurrency(item.currentGrossAmount)} bruto
                                                </p>
                                            </div>
                                            <div>
                                                <p className="text-xs font-medium text-slate-500">Nuevo</p>
                                                <p className="font-semibold text-slate-900" data-sensitive>
                                                    {formatCurrency(item.newNetAmount)} neto
                                                </p>
                                                <p className="text-xs text-slate-500" data-sensitive>
                                                    {formatCurrency(item.newGrossAmount)} bruto
                                                </p>
                                            </div>
                                        </div>
                                    </li>
                                ))}
                            </ul>
                        )}

                        {preview.count > 0 && (
                            <div className="grid grid-cols-2 gap-3 rounded-md border border-slate-200 bg-slate-50 p-3">
                                <div>
                                    <p className="text-xs font-medium text-slate-500">Total bruto actual</p>
                                    <p className="font-semibold text-slate-900" data-sensitive>
                                        {formatCurrency(preview.currentGrossTotal)}
                                    </p>
                                </div>
                                <div>
                                    <p className="text-xs font-medium text-slate-500">Total bruto nuevo</p>
                                    <p className="font-semibold text-slate-900" data-sensitive>
                                        {formatCurrency(preview.newGrossTotal)}
                                    </p>
                                </div>
                            </div>
                        )}

                        {preview.pendingCount > 0 && (
                            <p className="text-amber-800">
                                {preview.pendingCount === 1
                                    ? "1 turno sigue con un plus sin importe en la tarifa"
                                    : `${preview.pendingCount} turnos siguen con un plus sin importe en la tarifa`}
                            </p>
                        )}
                    </div>
                )}

                {canConfirm && (
                    <DialogFooter>
                        <Button
                            type="button"
                            className="min-h-11 w-full sm:w-auto"
                            disabled={applyMutation.isPending}
                            onClick={handleApply}
                        >
                            {applyMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                            Confirmar y recalcular
                        </Button>
                    </DialogFooter>
                )}
            </DialogContent>
        </Dialog>
    );
}
