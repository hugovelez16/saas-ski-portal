"use client";

import * as React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { useToast } from "@/hooks/use-toast";
import { formatErrorDetail } from "@/lib/api";
import {
    CompanyPlanMonth,
    listCompanyPlanMonths,
    setCompanyPlanMonth,
} from "@/lib/api/v2/company-plan-months";

const WINDOW_SIZE = 12;

interface MonthItem {
    key: string;
    label: string;
}

/** Ventana de 12 meses naturales desde el mes actual (hora local). */
function buildWindow(from: Date): MonthItem[] {
    const formatter = new Intl.DateTimeFormat("es-ES", { month: "long" });
    const items: MonthItem[] = [];
    for (let i = 0; i < WINDOW_SIZE; i++) {
        const date = new Date(from.getFullYear(), from.getMonth() + i, 1);
        const year = date.getFullYear();
        const month = String(date.getMonth() + 1).padStart(2, "0");
        items.push({
            key: `${year}-${month}-01`,
            label: `${formatter.format(date)} ${year}`,
        });
    }
    return items;
}

function errorDescription(error: unknown): string {
    const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
    return formatErrorDetail(detail) || "Inténtalo de nuevo.";
}

/**
 * Meses naturales activos/inactivos de la empresa (solo PA).
 * Un mes sin fila cuenta como inactivo.
 */
export function CompanyPlanMonths({ companyId }: { companyId: string }) {
    const { toast } = useToast();
    const queryClient = useQueryClient();
    const [months] = React.useState<MonthItem[]>(() => buildWindow(new Date()));
    const queryKey = ["companyPlanMonths", companyId];

    const { data: rows, isLoading, isError } = useQuery({
        queryKey,
        queryFn: () => listCompanyPlanMonths(companyId),
    });

    const activeByMonth = React.useMemo(() => {
        const map = new Map<string, boolean>();
        for (const row of rows ?? []) {
            map.set(row.month, row.is_active);
        }
        return map;
    }, [rows]);

    const mutation = useMutation({
        mutationFn: ({ month, isActive }: { month: string; isActive: boolean }) =>
            setCompanyPlanMonth(companyId, month, isActive),
        onSuccess: (updated) => {
            queryClient.setQueryData<CompanyPlanMonth[]>(queryKey, (previous = []) => {
                const others = previous.filter((row) => row.month !== updated.month);
                return [...others, updated].sort((a, b) => a.month.localeCompare(b.month));
            });
            toast({ title: "Meses activos actualizados" });
        },
        onError: (error) => {
            toast({
                variant: "destructive",
                title: "No se ha podido actualizar el mes",
                description: errorDescription(error),
            });
        },
    });

    if (isLoading) {
        return (
            <div className="flex items-center gap-2 py-4 text-sm text-muted-foreground" role="status">
                <Loader2 className="h-4 w-4 animate-spin" />
                Cargando meses activos...
            </div>
        );
    }

    if (isError) {
        return (
            <Alert variant="destructive">
                <AlertDescription>No se han podido cargar los meses activos de la empresa.</AlertDescription>
            </Alert>
        );
    }

    return (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {months.map((item) => {
                const checked = activeByMonth.get(item.key) ?? false;
                const isSaving = mutation.isPending && mutation.variables?.month === item.key;
                const inputId = `plan-month-${item.key}`;
                return (
                    <div key={item.key} className="flex items-center justify-between rounded-lg border px-4 py-3">
                        <Label htmlFor={inputId} className="text-sm font-medium">
                            {item.label}
                        </Label>
                        <Switch
                            id={inputId}
                            aria-label={`Activo en ${item.label}`}
                            checked={checked}
                            disabled={isSaving}
                            onCheckedChange={(next) =>
                                mutation.mutate({ month: item.key, isActive: next })
                            }
                        />
                    </div>
                );
            })}
        </div>
    );
}
