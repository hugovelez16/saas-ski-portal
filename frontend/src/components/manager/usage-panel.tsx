"use client";

import { useQuery } from "@tanstack/react-query";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getCompanyUsage, type UsagePanel as UsagePanelData } from "@/lib/api/v2/usage";
import { planLabel } from "@/lib/plan-names";
import { formatCurrency } from "@/lib/utils";

interface UsagePanelProps {
    companyId: string;
}

/** Texto de un limite incluido: null en planes comerciales significa ilimitado. */
function includedText(included: number | null): string {
    return included === null ? "(ilimitados)" : `(incluidos ${included})`;
}

/** Lineas de adicionales de un plan comercial. Sin excedente se indica explicitamente. */
function extrasLines(data: UsagePanelData): string[] {
    const lines: string[] = [];
    if (data.extra_monitors !== null && data.extra_monitors > 0) {
        const noun = data.extra_monitors === 1 ? "monitor" : "monitores";
        lines.push(`Adicionales: ${data.extra_monitors} ${noun}`);
    }
    if (data.extra_managers !== null && data.extra_managers > 0) {
        const noun = data.extra_managers === 1 ? "responsable" : "responsables";
        lines.push(`Adicionales: ${data.extra_managers} ${noun}`);
    }
    if (lines.length > 0) return lines;
    if (data.extra_monitors === null || data.extra_managers === null) return ["Adicionales: sin dato"];
    return ["Adicionales: ninguno"];
}

function importeText(data: UsagePanelData): string {
    if (data.plan_kind === "custom") {
        return "Importe previsto: no disponible para planes personalizados";
    }
    if (data.estimated_total === null) return "Importe previsto: sin dato";
    return `Importe previsto: ${formatCurrency(data.estimated_total)} (sin IVA)`;
}

function UsageDetail({ data }: { data: UsagePanelData }) {
    if (data.plan_kind === "none") {
        return <p className="text-sm text-muted-foreground">Sin plan asignado</p>;
    }

    const isCommercial = data.plan_kind === "commercial";
    const monitorsLimit = isCommercial ? ` ${includedText(data.included_monitors)}` : "";
    const managersLimit = isCommercial ? ` ${includedText(data.included_managers)}` : "";

    return (
        <div className="flex flex-col gap-2 text-sm">
            <p className="font-medium text-slate-900 dark:text-slate-100">{data.plan ? planLabel(data.plan) : ""}</p>
            <p>
                {data.peak_monitors === null
                    ? "Monitores: sin dato"
                    : `Monitores: ${data.peak_monitors}${monitorsLimit}`}
            </p>
            <p>
                {data.peak_managers === null
                    ? "Responsables: sin dato"
                    : `Responsables: ${data.peak_managers}${managersLimit}`}
            </p>
            {isCommercial &&
                extrasLines(data).map((line) => <p key={line}>{line}</p>)}
            <p data-sensitive data-selectable>{importeText(data)}</p>
        </div>
    );
}

export function UsagePanel({ companyId }: UsagePanelProps) {
    const { data, isLoading, isError } = useQuery({
        queryKey: ["company-usage", companyId],
        queryFn: () => getCompanyUsage(companyId),
    });

    return (
        <Card className="shadow-sm">
            <CardHeader className="pb-2">
                <CardTitle className="text-sm font-medium text-slate-500 uppercase tracking-wider">
                    Consumo del mes
                </CardTitle>
            </CardHeader>
            <CardContent>
                {isLoading && <p className="text-sm text-muted-foreground">Cargando consumo...</p>}
                {isError && (
                    <Alert variant="destructive">
                        <AlertDescription>No se pudo cargar el consumo</AlertDescription>
                    </Alert>
                )}
                {data && <UsageDetail data={data} />}
            </CardContent>
        </Card>
    );
}
