"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getUsageReport, type UsageReportRow } from "@/lib/api/v2/usage";
import { planLabel } from "@/lib/plan-names";

const MONTH_INPUT_ID = "usage-report-month";

function planText(row: UsageReportRow): string {
    return row.plan ? planLabel(row.plan) : "Sin plan";
}

function monthActiveText(value: boolean | null): string {
    if (value === null) return "Sin definir";
    return value ? "Si" : "No";
}

function peakText(value: number | null): string {
    return value === null ? "Sin dato" : String(value);
}

/** Informe de consumo por escuela para administracion. El mes se elige en YYYY-MM. */
export function UsageReport() {
    const [month, setMonth] = useState(() => format(new Date(), "yyyy-MM"));

    const { data, isLoading, isError } = useQuery({
        queryKey: ["usage-report", month],
        queryFn: () => getUsageReport(month),
    });

    const rows = data?.rows ?? [];

    return (
        <div className="flex flex-col gap-6">
            <div className="flex flex-col gap-2 max-w-xs">
                <Label htmlFor={MONTH_INPUT_ID}>Mes</Label>
                <Input
                    id={MONTH_INPUT_ID}
                    type="month"
                    value={month}
                    onChange={(event) => setMonth(event.target.value)}
                />
            </div>

            {isError && (
                <Alert variant="destructive">
                    <AlertDescription>No se pudo cargar el informe</AlertDescription>
                </Alert>
            )}

            {isLoading && <p className="text-sm text-muted-foreground">Cargando informe...</p>}

            {data && rows.length === 0 && (
                <p className="text-sm text-muted-foreground">No hay escuelas</p>
            )}

            {data && rows.length > 0 && (
                <Card className="shadow-sm overflow-x-auto">
                    <CardContent className="pt-6">
                        <table className="w-full caption-bottom text-sm">
                            <thead className="[&_tr]:border-b">
                                <tr className="border-b">
                                    <th className="h-12 px-4 text-left align-middle font-medium text-muted-foreground">Escuela</th>
                                    <th className="h-12 px-4 text-left align-middle font-medium text-muted-foreground">Plan</th>
                                    <th className="h-12 px-4 text-left align-middle font-medium text-muted-foreground">Mes activo</th>
                                    <th className="h-12 px-4 text-left align-middle font-medium text-muted-foreground">Monitores (pico)</th>
                                    <th className="h-12 px-4 text-left align-middle font-medium text-muted-foreground">Responsables (pico)</th>
                                </tr>
                            </thead>
                            <tbody>
                                {rows.map((row) => (
                                    <tr key={row.company_id} className="border-b transition-colors hover:bg-muted/50">
                                        <td className="p-4 align-middle font-medium">{row.company_name}</td>
                                        <td className="p-4 align-middle">{planText(row)}</td>
                                        <td className="p-4 align-middle">{monthActiveText(row.month_active)}</td>
                                        <td className="p-4 align-middle">{peakText(row.peak_monitors)}</td>
                                        <td className="p-4 align-middle">{peakText(row.peak_managers)}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </CardContent>
                </Card>
            )}
        </div>
    );
}
