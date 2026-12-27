"use client";
export const dynamic = "force-dynamic";


import { useQuery, useQueryClient } from "@tanstack/react-query";
import { getCompaniesDetailed } from "@/lib/api/companies";
import { useAuth } from "@/context/AuthContext";
import { describeLoadError } from "@/lib/api";
import { getAllWorkLogs } from "@/lib/api/v2/work-log-queries";
import { useState, useMemo } from "react";
import {
    Table,
    TableBody,
    TableCell,
    TableHead,
    TableHeader,
    TableRow,
} from "@/components/ui/data-table";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { ArrowUp, ArrowDown, ArrowUpDown, User as UserIcon, Calendar, Sparkles, Moon } from "lucide-react";
// Issue #645: esqueleto de lista durante la carga.
import { ListSkeleton } from "@/components/ui/skeletons";
import { FilterBar, FilterConfig } from "@/components/ui/filter-bar";
import { WorkLogsTable } from "@/components/work-log/work-logs-table";
import { Badge } from "@/components/ui/badge";
import { getWorklogTypeLabel } from "@/lib/worklog-definitions";

export default function ManagerShiftsPage() {
    const { user } = useAuth();
    const queryClient = useQueryClient();
    const [filters, setFilters] = useState<Record<string, any>>({});

    // Fetch companies
    const { data: companies = [], isLoading: loadingCompanies } = useQuery({
        queryFn: getCompaniesDetailed,
        queryKey: ["companiesDetailed"],
    });

    const selectedCompanyId = user?.activeCompanyId || null;

    const { data: workLogs = [], isLoading: loadingLogs, error: logsError } = useQuery({
        queryFn: async () => {
            if (!selectedCompanyId) return [];
            return getAllWorkLogs({ companyId: selectedCompanyId });
        },
        queryKey: ["companyWorkLogs", selectedCompanyId],
        enabled: !!selectedCompanyId
    });

    const selectedCompany = useMemo(() => companies.find(c => c.id === selectedCompanyId), [companies, selectedCompanyId]);

    const memberOptions = useMemo(() => {
        if (!selectedCompany) return [];
        return selectedCompany.members
            .filter(m => m.user)
            .map(m => ({
                label: `${m.user!.firstName} ${m.user!.lastName}`,
                value: m.userId
            }));
    }, [selectedCompany]);

    const typeOptions = useMemo(() => {
        if (!selectedCompany?.worklogDefinitions) {
            return [
                { label: "Particular", value: "particular" },
                { label: "Tutorial", value: "tutorial" }
            ];
        }
        return Object.keys(selectedCompany.worklogDefinitions).map(key => ({
            label: getWorklogTypeLabel(selectedCompany.worklogDefinitions, key),
            value: key
        }));
    }, [selectedCompany]);

    const logsWithMeta = useMemo(() => {
        return workLogs.map(log => {
            const member = selectedCompany?.members.find(m => m.userId === log.userId);
            return {
                ...log,
                userName: member ? `${member.user?.firstName} ${member.user?.lastName}` : 'Desconocido',
                userEmail: member?.user?.email
            };
        }).filter(log => {
            if (filters.userId && filters.userId.length > 0 && !filters.userId.includes(log.userId)) return false;
            if (filters.type && filters.type.length > 0 && !filters.type.includes(log.type)) return false;
            if (filters.date) {
                const { from, to } = filters.date;
                const d = new Date(log.startDate);
                if (from && d < from) return false;
                if (to && d > to) return false;
            }
            return true;
        });
    }, [workLogs, selectedCompany, filters]);



    if (loadingCompanies) {
        // Issue #645: esqueleto de lista en lugar de texto de carga.
        return <div className="p-8"><ListSkeleton rows={5} /></div>;
    }

    const filterConfig: FilterConfig[] = [
        { id: "date", label: "Rango de fechas", type: "date-range" },
        { id: "userId", label: "Usuario", type: "select", options: memberOptions },
        { id: "type", label: "Tipo", type: "select", options: typeOptions },
    ];

    return (
        <div className="space-y-6">
            <div>
                <h1 className="text-3xl font-bold tracking-tight">Turnos y Partes</h1>
                <p className="text-muted-foreground">Visualiza y gestiona los partes de trabajo de tus empresas.</p>
            </div>

            <div className="space-y-4">
                <FilterBar config={filterConfig} onFilterChange={setFilters} />

                <WorkLogsTable
                    data={logsWithMeta}
                    companies={companies}
                    fixedCompanyId={selectedCompanyId || undefined}
                    showUserColumn={true}
                    readOnly={false}
                    onUpdate={() => {
                        queryClient.invalidateQueries({ queryKey: ["companyWorkLogs", selectedCompanyId] });
                    }}
                    isLoading={loadingLogs}
                    error={logsError ? describeLoadError(logsError, "No se pudieron cargar los turnos.") : null}
                />

                <div className="text-xs text-muted-foreground text-right">
                    Mostrando {logsWithMeta.length} registros
                </div>
            </div>
        </div>
    );
}
