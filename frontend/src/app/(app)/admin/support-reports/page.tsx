"use client";
export const dynamic = "force-dynamic";

import { Fragment, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { CheckCircle2, ChevronDown, ChevronUp, LifeBuoy, RotateCcw } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/hooks/use-toast";
import {
    AdminSupportReportItem,
    AdminSupportReportParams,
    SupportReportStatus,
    SupportReportType,
    getAdminSupportReports,
    updateSupportReportStatus,
} from "@/lib/api/v2/support";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const PAGE_SIZE = 50;
// Radix Select no admite value vacio; este valor centinela representa "todos".
const ALL = "__all__";

interface Filters {
    status: SupportReportStatus | "";
    type: SupportReportType | "";
}

const EMPTY_FILTERS: Filters = {
    status: "",
    type: "",
};

function buildParams(filters: Filters, offset: number): AdminSupportReportParams {
    return {
        status: filters.status || undefined,
        type: filters.type || undefined,
        limit: PAGE_SIZE,
        offset,
    };
}

function formatDate(iso: string): string {
    return format(new Date(iso), "dd/MM/yyyy HH:mm:ss");
}

function JsonBlock({ label, value }: { label: string; value: Record<string, unknown> | null }) {
    return (
        <div className="space-y-1">
            <p className="text-xs font-medium text-slate-500">{label}</p>
            <pre className="overflow-x-auto rounded border bg-white p-2 text-xs">
                {value === null ? "-" : JSON.stringify(value, null, 2)}
            </pre>
        </div>
    );
}

export default function AdminSupportReportsPage() {
    const router = useRouter();
    const queryClient = useQueryClient();
    const { toast } = useToast();
    const { user, loading } = useAuth();

    const isPlatformAdmin = Boolean(user?.role === "admin" || user?.isPlatformAdmin);

    const [draft, setDraft] = useState<Filters>(EMPTY_FILTERS);
    const [applied, setApplied] = useState<Filters>(EMPTY_FILTERS);
    const [offset, setOffset] = useState(0);
    const [expandedId, setExpandedId] = useState<string | null>(null);

    const { data: reportsPage, isLoading, isError } = useQuery({
        queryKey: ["admin-support-reports", applied, offset],
        queryFn: () => getAdminSupportReports(buildParams(applied, offset)),
        enabled: isPlatformAdmin,
    });

    const statusMutation = useMutation({
        mutationFn: ({ id, status }: { id: string; status: SupportReportStatus }) =>
            updateSupportReportStatus(id, status),
        onSuccess: (updated) => {
            queryClient.invalidateQueries({ queryKey: ["admin-support-reports"] });
            toast({
                title: updated.status === "resuelto" ? "Reporte resuelto" : "Reporte reabierto",
                description:
                    updated.status === "resuelto"
                        ? "El reporte ha quedado marcado como resuelto."
                        : "El reporte ha vuelto al estado nuevo.",
            });
        },
        onError: () => {
            toast({
                variant: "destructive",
                title: "Error",
                description: "No se pudo actualizar el estado del reporte.",
            });
        },
    });

    useEffect(() => {
        if (!loading && user && !isPlatformAdmin) {
            router.replace("/dashboard");
        }
    }, [loading, user, isPlatformAdmin, router]);

    if (!isPlatformAdmin) return null;

    const items: AdminSupportReportItem[] = reportsPage?.items ?? [];
    const total = reportsPage?.total ?? 0;
    const hasPrev = offset > 0;
    const hasNext = offset + PAGE_SIZE < total;

    const applyFilters = () => {
        setApplied(draft);
        setOffset(0);
        setExpandedId(null);
    };

    const clearFilters = () => {
        setDraft(EMPTY_FILTERS);
        setApplied(EMPTY_FILTERS);
        setOffset(0);
        setExpandedId(null);
    };

    const goToPage = (newOffset: number) => {
        setOffset(Math.max(0, newOffset));
        setExpandedId(null);
    };

    return (
        <div className="space-y-6">
            <div>
                <h1 className="flex items-center gap-2 text-2xl font-bold">
                    <LifeBuoy className="h-6 w-6" />
                    Reportes de soporte
                </h1>
                <p className="text-sm text-muted-foreground">
                    Incidencias y errores enviados por los usuarios de la plataforma.
                </p>
            </div>

            <Card>
                <CardContent className="grid grid-cols-1 gap-4 pt-6 md:grid-cols-2">
                    <div className="space-y-1">
                        <Label>Estado</Label>
                        <Select
                            value={draft.status || ALL}
                            onValueChange={(v) =>
                                setDraft({ ...draft, status: v === ALL ? "" : (v as SupportReportStatus) })
                            }
                        >
                            <SelectTrigger>
                                <SelectValue placeholder="Todos" />
                            </SelectTrigger>
                            <SelectContent>
                                <SelectItem value={ALL}>Todos</SelectItem>
                                <SelectItem value="nuevo">Nuevo</SelectItem>
                                <SelectItem value="resuelto">Resuelto</SelectItem>
                            </SelectContent>
                        </Select>
                    </div>

                    <div className="space-y-1">
                        <Label>Tipo</Label>
                        <Select
                            value={draft.type || ALL}
                            onValueChange={(v) =>
                                setDraft({ ...draft, type: v === ALL ? "" : (v as SupportReportType) })
                            }
                        >
                            <SelectTrigger>
                                <SelectValue placeholder="Todos" />
                            </SelectTrigger>
                            <SelectContent>
                                <SelectItem value={ALL}>Todos</SelectItem>
                                <SelectItem value="manual">Manual</SelectItem>
                                <SelectItem value="error">Error</SelectItem>
                            </SelectContent>
                        </Select>
                    </div>

                    <div className="flex items-center gap-2 md:col-span-2">
                        <Button onClick={applyFilters}>Aplicar filtros</Button>
                        <Button variant="outline" onClick={clearFilters}>
                            Limpiar
                        </Button>
                    </div>
                </CardContent>
            </Card>

            <Card>
                <CardContent className="pt-6">
                    {isLoading && <p className="text-sm text-muted-foreground">Cargando reportes...</p>}
                    {isError && (
                        <p className="text-sm text-red-600">No se pudieron cargar los reportes de soporte.</p>
                    )}

                    {!isLoading && !isError && (
                        <div className="overflow-x-auto">
                            <table className="w-full text-left text-sm">
                                <thead className="border-b text-slate-500">
                                    <tr>
                                        <th className="px-3 py-2 font-medium">Fecha</th>
                                        <th className="px-3 py-2 font-medium">Tipo</th>
                                        <th className="px-3 py-2 font-medium">Estado</th>
                                        <th className="px-3 py-2 font-medium">Asunto</th>
                                        <th className="px-3 py-2 font-medium">Autor</th>
                                        <th className="px-3 py-2 font-medium">Empresa</th>
                                        <th className="px-3 py-2 font-medium">Acciones</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {items.length === 0 && (
                                        <tr>
                                            <td colSpan={7} className="px-3 py-6 text-center text-muted-foreground">
                                                No hay reportes para los filtros seleccionados.
                                            </td>
                                        </tr>
                                    )}
                                    {items.map((report) => {
                                        const expanded = expandedId === report.id;
                                        const nextStatus: SupportReportStatus =
                                            report.status === "nuevo" ? "resuelto" : "nuevo";
                                        const isUpdatingThis =
                                            statusMutation.isPending && statusMutation.variables?.id === report.id;
                                        return (
                                            <Fragment key={report.id}>
                                                <tr className="border-b">
                                                    <td className="whitespace-nowrap px-3 py-2">
                                                        {formatDate(report.createdAt)}
                                                    </td>
                                                    <td className="px-3 py-2">
                                                        <Badge variant="outline">
                                                            {report.type === "error" ? "Error" : "Manual"}
                                                        </Badge>
                                                    </td>
                                                    <td className="px-3 py-2">
                                                        <Badge
                                                            variant={report.status === "resuelto" ? "secondary" : "default"}
                                                        >
                                                            {report.status === "resuelto" ? "Resuelto" : "Nuevo"}
                                                        </Badge>
                                                    </td>
                                                    <td className="px-3 py-2">{report.subject ?? "-"}</td>
                                                    <td className="px-3 py-2" data-selectable>
                                                        {report.userEmail ?? report.userId}
                                                    </td>
                                                    <td className="px-3 py-2">
                                                        {report.companyName ?? report.companyId ?? "-"}
                                                    </td>
                                                    <td className="px-3 py-2">
                                                        <div className="flex flex-wrap items-center gap-2">
                                                            <Button
                                                                variant="outline"
                                                                size="sm"
                                                                disabled={isUpdatingThis}
                                                                onClick={() =>
                                                                    statusMutation.mutate({
                                                                        id: report.id,
                                                                        status: nextStatus,
                                                                    })
                                                                }
                                                            >
                                                                {report.status === "nuevo" ? (
                                                                    <>
                                                                        <CheckCircle2 className="mr-1 h-4 w-4" />
                                                                        Marcar resuelto
                                                                    </>
                                                                ) : (
                                                                    <>
                                                                        <RotateCcw className="mr-1 h-4 w-4" />
                                                                        Reabrir
                                                                    </>
                                                                )}
                                                            </Button>
                                                            <Button
                                                                variant="ghost"
                                                                size="sm"
                                                                aria-expanded={expanded}
                                                                onClick={() =>
                                                                    setExpandedId(expanded ? null : report.id)
                                                                }
                                                            >
                                                                {expanded ? (
                                                                    <ChevronUp className="h-4 w-4" />
                                                                ) : (
                                                                    <ChevronDown className="h-4 w-4" />
                                                                )}
                                                                {expanded ? "Ocultar" : "Ver"}
                                                            </Button>
                                                        </div>
                                                    </td>
                                                </tr>
                                                {expanded && (
                                                    <tr className="border-b bg-slate-50">
                                                        <td colSpan={7} className="px-3 py-4">
                                                            <div className="space-y-4">
                                                                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                                                                    <div className="space-y-1">
                                                                        <p className="text-xs font-medium text-slate-500">
                                                                            Autor
                                                                        </p>
                                                                        <p className="text-sm" data-selectable>
                                                                            {report.userEmail ?? report.userId}
                                                                        </p>
                                                                    </div>
                                                                    <div className="space-y-1">
                                                                        <p className="text-xs font-medium text-slate-500">
                                                                            Empresa
                                                                        </p>
                                                                        <p className="text-sm">
                                                                            {report.companyName ?? report.companyId ?? "-"}
                                                                        </p>
                                                                    </div>
                                                                    <div className="space-y-1">
                                                                        <p className="text-xs font-medium text-slate-500">
                                                                            URL
                                                                        </p>
                                                                        <p className="break-all font-mono text-xs" data-selectable>
                                                                            {report.url ?? "-"}
                                                                        </p>
                                                                    </div>
                                                                </div>

                                                                <div className="space-y-1">
                                                                    <p className="text-xs font-medium text-slate-500">
                                                                        Asunto
                                                                    </p>
                                                                    <p className="text-sm">{report.subject ?? "-"}</p>
                                                                </div>

                                                                <div className="space-y-1">
                                                                    <p className="text-xs font-medium text-slate-500">
                                                                        Descripción
                                                                    </p>
                                                                    <p className="whitespace-pre-wrap rounded border bg-white p-2 text-sm">
                                                                        {report.description ?? "-"}
                                                                    </p>
                                                                </div>

                                                                <div className="space-y-1">
                                                                    <p className="text-xs font-medium text-slate-500">
                                                                        User-Agent
                                                                    </p>
                                                                    <p className="break-all font-mono text-xs">
                                                                        {report.userAgent ?? "-"}
                                                                    </p>
                                                                </div>

                                                                <JsonBlock
                                                                    label="Detalle técnico"
                                                                    value={report.technicalDetail}
                                                                />
                                                            </div>
                                                        </td>
                                                    </tr>
                                                )}
                                            </Fragment>
                                        );
                                    })}
                                </tbody>
                            </table>
                        </div>
                    )}

                    {!isLoading && !isError && (
                        <div className="mt-4 flex items-center justify-between text-sm">
                            <span className="text-muted-foreground">
                                {total === 0
                                    ? "0 reportes"
                                    : `Mostrando ${offset + 1}-${Math.min(offset + items.length, total)} de ${total}`}
                            </span>
                            <div className="flex items-center gap-2">
                                <Button
                                    variant="outline"
                                    size="sm"
                                    disabled={!hasPrev}
                                    onClick={() => goToPage(offset - PAGE_SIZE)}
                                >
                                    Anterior
                                </Button>
                                <Button
                                    variant="outline"
                                    size="sm"
                                    disabled={!hasNext}
                                    onClick={() => goToPage(offset + PAGE_SIZE)}
                                >
                                    Siguiente
                                </Button>
                            </div>
                        </div>
                    )}
                </CardContent>
            </Card>
        </div>
    );
}
