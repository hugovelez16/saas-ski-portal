"use client";
export const dynamic = "force-dynamic";

import { UsageReport } from "@/components/admin/usage-report";

export default function AdminUsageReportPage() {
    return (
        <div className="flex flex-col gap-6 p-6">
            <div>
                <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100">Informe de uso</h1>
                <p className="text-muted-foreground text-sm">Consumo de monitores y responsables por escuela y mes.</p>
            </div>
            <UsageReport />
        </div>
    );
}
