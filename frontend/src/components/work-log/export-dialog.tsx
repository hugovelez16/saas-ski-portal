"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
    DialogTrigger,
} from "@/components/ui/dialog";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Download } from "lucide-react";
import type { Company, WorkLog } from "@/lib/types";
import { format } from "date-fns";
import { mkConfig, generateCsv, download } from "export-to-csv";
import { getWorklogTypeLabel } from "@/lib/worklog-definitions";
import { sanitizeCsvText, toDecimalComma } from "@/lib/csv";

interface ExportLogsDialogProps {
    workLogs: WorkLog[];
    /** Empresas con sus definiciones de turno, para mostrar el tipo con su etiqueta. */
    companies?: Company[];
}

const COLUMNS = [
    { id: 'date', label: 'Fecha' },
    { id: 'type', label: 'Tipo' },
    { id: 'description', label: 'Descripción' },
    { id: 'duration', label: 'Duración (horas)' },
    { id: 'grossAmount', label: 'Importe bruto' },
    { id: 'netAmount', label: 'Importe neto' },
    { id: 'rate', label: 'Tarifa por hora' },
    { id: 'companyName', label: 'Empresa' }
];

export function ExportLogsDialog({ workLogs, companies = [] }: ExportLogsDialogProps) {
    const [selectedColumns, setSelectedColumns] = useState<string[]>(COLUMNS.map(c => c.id));
    const [isOpen, setIsOpen] = useState(false);

    const toggleColumn = (id: string) => {
        setSelectedColumns(prev =>
            prev.includes(id) ? prev.filter(c => c !== id) : [...prev, id]
        );
    };

    const handleExport = () => {
        // Decimales con coma: el separador de campos es ";" para que Excel en espanol separe bien las columnas
        const csvConfig = mkConfig({
            useKeysAsHeaders: true,
            fieldSeparator: ";",
            filename: `partes-de-trabajo-${format(new Date(), 'yyyy-MM-dd')}`,
        });

        const data = workLogs.map(log => {
            const row: any = {};
            const logCompany = companies.find(c => c.id === log.companyId);
            if (selectedColumns.includes('date')) row.Fecha = sanitizeCsvText(log.date || `${log.startDate} - ${log.endDate}`);
            if (selectedColumns.includes('type')) row.Tipo = sanitizeCsvText(getWorklogTypeLabel(logCompany?.worklogDefinitions, log.type));
            if (selectedColumns.includes('description')) row['Descripción'] = sanitizeCsvText(log.description);
            if (selectedColumns.includes('duration')) row['Duración (horas)'] = log.duration == null ? '' : toDecimalComma(Number(log.duration));
            if (selectedColumns.includes('grossAmount')) row.Importe_Bruto = log.grossAmount == null ? '' : toDecimalComma(Number(log.grossAmount));
            if (selectedColumns.includes('netAmount')) row.Importe_Neto = log.netAmount == null ? '' : toDecimalComma(Number(log.netAmount));
            if (selectedColumns.includes('rate')) row['Tarifa por hora'] = toDecimalComma(Number(log.calculationSnapshot?.rate_applied) || 0);
            if (selectedColumns.includes('companyName')) row.Empresa = sanitizeCsvText(logCompany?.name || 'Desconocida');
            return row;
        });

        const csv = generateCsv(csvConfig)(data);
        download(csvConfig)(csv);
        setIsOpen(false);
    };

    return (
        <Dialog open={isOpen} onOpenChange={setIsOpen}>
            <DialogTrigger asChild>
                <Button variant="outline" size="sm">
                    <Download className="mr-2 h-4 w-4" />
                    Exportar CSV
                </Button>
            </DialogTrigger>
            <DialogContent dismissOutside="if-untouched" className="sm:max-w-[425px]">
                <DialogHeader>
                    <DialogTitle>Exportar turnos</DialogTitle>
                    <DialogDescription>
                        Selecciona las columnas que quieres incluir en la exportación CSV.
                    </DialogDescription>
                </DialogHeader>
                <div className="grid gap-4 py-4">
                    <div className="grid grid-cols-2 gap-4">
                        {COLUMNS.map((col) => (
                            <div key={col.id} className="flex items-center space-x-2">
                                <Checkbox
                                    id={col.id}
                                    checked={selectedColumns.includes(col.id)}
                                    onCheckedChange={() => toggleColumn(col.id)}
                                />
                                <Label htmlFor={col.id}>{col.label}</Label>
                            </div>
                        ))}
                    </div>
                </div>
                <DialogFooter>
                    <Button onClick={handleExport}>Descargar CSV</Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    );
}
