"use client";

import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { DynamicBillingRow } from "@/lib/types";
import { getWorklogTypeLabel } from "@/lib/worklog-definitions";
import { useState, useMemo } from "react";
import { BillingBreakdownDialog } from "./billing-breakdown-dialog";
import { ColumnDef } from "@tanstack/react-table";

interface BillingTableProps {
    data: DynamicBillingRow[];
    worklogDefs: Record<string, { unit: string; label: string }>;
    isLoading?: boolean;
}

export function BillingTable({ data, worklogDefs, isLoading }: BillingTableProps) {
    const [selectedRow, setSelectedRow] = useState<DynamicBillingRow | null>(null);

    const columns = useMemo<ColumnDef<DynamicBillingRow>[]>(() => {
        const cols: ColumnDef<DynamicBillingRow>[] = [
            {
                accessorKey: 'userName',
                header: 'Nombre del usuario',
                cell: ({ row }) => (
                    <div className="flex flex-col">
                        <div className="flex items-center gap-1.5">
                            <span className="text-sm font-semibold text-slate-900 dark:text-slate-100" data-sensitive>
                                {row.original.userName}
                            </span>
                            {row.original.isActive === false && (
                                <Badge variant="outline" className="text-[10px] px-1.5 h-5 text-muted-foreground">
                                    Inactivo
                                </Badge>
                            )}
                        </div>
                        <span className="text-xs text-muted-foreground" data-sensitive>{row.original.userEmail}</span>
                    </div>
                ),
            },
            {
                id: 'logsCount',
                header: () => <div className="text-right pr-4">Registros</div>,
                meta: { label: 'Registros' },
                cell: ({ row }) => (
                    <div className="text-right font-medium text-slate-500 pr-4">
                        {row.original.logsCount}
                    </div>
                ),
            },
            // Una columna por tipo definido en worklogDefs
            ...Object.entries(worklogDefs).map(([typeKey, def]) => ({
                id: typeKey,
                header: () => <div className="text-right">{getWorklogTypeLabel(worklogDefs, typeKey)}</div>,
                meta: { label: getWorklogTypeLabel(worklogDefs, typeKey) },
                cell: ({ row }: { row: { original: DynamicBillingRow } }) => {
                    const summary = row.original.byType[typeKey];
                    if (!summary || summary.quantity === 0) {
                        return <div className="text-right text-muted-foreground">—</div>;
                    }
                    const qty = def.unit === 'hours'
                        ? `${summary.quantity.toFixed(2)} h`
                        : def.unit === 'fixed'
                            ? `${summary.quantity} serv.`
                            : `${summary.quantity} días`;
                    return <div className="text-right">{qty}</div>;
                },
            } as ColumnDef<DynamicBillingRow>)),
            // Columna fija Total Bruto (siempre última)
            {
                id: 'totalGross',
                header: () => <div className="text-right">Total Bruto</div>,
                meta: { label: 'Total Bruto' },
                cell: ({ row }) => (
                    <div className="text-right font-bold text-emerald-600 dark:text-emerald-400" data-sensitive>
                        {new Intl.NumberFormat('es-ES', { style: 'currency', currency: 'EUR' })
                            .format(row.original.totalGross ?? row.original.totalNet ?? 0)}
                    </div>
                ),
            },
        ];
        return cols;
    }, [worklogDefs]);

    if (isLoading) {
        return <div className="p-8 text-center text-muted-foreground">Cargando facturación...</div>;
    }

    return (
        <div className="space-y-4">
            <DataTable
                columns={columns}
                data={data}
                onRowClick={(row) => setSelectedRow(row)}
                searchKey="userName"
                searchPlaceholder="Buscar por nombre..."
            />

            <BillingBreakdownDialog
                open={!!selectedRow}
                onOpenChange={(open) => !open && setSelectedRow(null)}
                row={selectedRow}
                worklogDefs={worklogDefs}
            />
        </div>
    );
}
