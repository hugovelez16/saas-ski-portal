"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { getCompaniesDetailed, updateCompany, CompanyUpdatePayload } from "@/lib/api/companies";
import { CompanyWithMembers } from "@/lib/types";
import { CompanyDialog } from "@/components/admin/company-dialog";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Building2, Users, Wallet, Search, LayoutGrid, List, ChevronRight } from "lucide-react";
import { useNavRouter } from "@/hooks/use-nav-router";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useToast } from "@/hooks/use-toast";
import { usePermissions } from "@/hooks/use-permissions";
import { useState, useEffect, useMemo } from "react";
import { formatPercentage } from "@/lib/utils";

type ViewMode = "cards" | "list";

// Cambio pendiente de confirmacion antes de llamar a PUT /companies/:id.
type PendingChange = {
    company: CompanyWithMembers;
    field: "isActive" | "isManaged";
    value: boolean;
};

function formatCompanyTaxesSummary(taxConfig?: Record<string, number> | null): string {
    const entries = Object.entries(taxConfig ?? {}).filter(
        ([name, rate]) => name.trim().length > 0 && typeof rate === "number" && Number.isFinite(rate),
    );
    if (entries.length === 0) return "Sin retenciones";
    return entries.map(([name, rate]) => `${name}: ${formatPercentage(rate)}`).join(" · ");
}

function describePendingChange(change: PendingChange) {
    if (change.field === "isActive") {
        return change.value
            ? { title: "Reactivar empresa", description: "La empresa volvera a estar activa y sus miembros podran operar.", confirm: "Reactivar" }
            : { title: "Suspender empresa", description: "Los miembros de la empresa no podran operar mientras este suspendida.", confirm: "Suspender" };
    }
    return change.value
        ? { title: "Activar modo gestionada", description: "La direccion central fijara tarifas y gestionara turnos.", confirm: "Activar" }
        : { title: "Desactivar modo gestionada", description: "La empresa pasara a modo autonomo.", confirm: "Desactivar" };
}

export default function AdminCompaniesPage() {
    const router = useNavRouter();
    const { toast } = useToast();
    const queryClient = useQueryClient();
    const { canEditCompany } = usePermissions();
    const [searchQuery, setSearchQuery] = useState("");
    const [viewMode, setViewMode] = useState<ViewMode>("cards");
    const [pendingChange, setPendingChange] = useState<PendingChange | null>(null);
    const [suspendReason, setSuspendReason] = useState("");

    useEffect(() => {
        const savedMode = localStorage.getItem("admin_companies_view_mode") as ViewMode;
        if (savedMode === "cards" || savedMode === "list") {
            setViewMode(savedMode);
        }
    }, []);

    const handleViewModeChange = (mode: ViewMode) => {
        setViewMode(mode);
        localStorage.setItem("admin_companies_view_mode", mode);
    };

    const { data: companies = [], isLoading } = useQuery({
        queryFn: () => getCompaniesDetailed({ asAdmin: true }),
        queryKey: ["companiesDetailed"],
    });

    const updateCompanyMutation = useMutation({
        mutationFn: ({ companyId, data }: { companyId: string; data: CompanyUpdatePayload }) =>
            updateCompany(companyId, data),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ["companiesDetailed"] });
            toast({ title: "Configuracion de empresa actualizada" });
            setPendingChange(null);
            setSuspendReason("");
        },
    });

    const confirmPendingChange = () => {
        if (!pendingChange) return;
        const { company, field, value } = pendingChange;
        const data: CompanyUpdatePayload = field === "isActive" ? { isActive: value } : { isManaged: value };
        const reason = suspendReason.trim();
        if (field === "isActive" && !value && reason) {
            data.reason = reason;
        }
        updateCompanyMutation.mutate({ companyId: company.id, data });
    };

    const closePendingChange = () => {
        setPendingChange(null);
        setSuspendReason("");
    };

    const filteredCompanies = useMemo(() => {
        const query = searchQuery.trim().toLowerCase();
        const filtered = companies.filter(company =>
            company.name.toLowerCase().includes(query)
        );

        return filtered.sort((a, b) => {
            const aActive = a.isActive !== false;
            const bActive = b.isActive !== false;

            // 1. Activas primero, inactivas/suspendidas al final
            if (aActive !== bActive) {
                return aActive ? -1 : 1;
            }

            // 2. Orden alfabético por nombre
            return a.name.localeCompare(b.name, "es", { sensitivity: "base" });
        });
    }, [companies, searchQuery]);


    if (isLoading) {
        return <div className="p-8 text-center">Cargando empresas...</div>;
    }

    return (
        <div className="space-y-6">
            <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
                <div className="flex items-center gap-2">
                    <Building2 className="h-7 w-7 text-slate-900 dark:text-slate-100" />
                    <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
                        Gestión de Empresas
                    </h1>
                </div>
                <div className="flex flex-wrap items-center gap-3 w-full md:w-auto">
                    <div className="relative w-full md:w-64">
                        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                        <Input
                            placeholder="Buscar empresa..."
                            className="pl-9 bg-white border-slate-200"
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                        />
                    </div>

                    <div className="flex items-center bg-slate-100 p-1 rounded-lg border border-slate-200">
                        <Button
                            type="button"
                            variant={viewMode === "cards" ? "default" : "ghost"}
                            size="sm"
                            className={`h-8 px-2.5 text-xs gap-1.5 ${viewMode === "cards" ? "bg-white text-slate-900 shadow-sm hover:bg-white" : "text-slate-600 hover:text-slate-900 hover:bg-slate-200/60"}`}
                            onClick={() => handleViewModeChange("cards")}
                            title="Vista en cuadrícula de tarjetas"
                        >
                            <LayoutGrid className="h-4 w-4" />
                            <span className="hidden sm:inline">Tarjetas</span>
                        </Button>
                        <Button
                            type="button"
                            variant={viewMode === "list" ? "default" : "ghost"}
                            size="sm"
                            className={`h-8 px-2.5 text-xs gap-1.5 ${viewMode === "list" ? "bg-white text-slate-900 shadow-sm hover:bg-white" : "text-slate-600 hover:text-slate-900 hover:bg-slate-200/60"}`}
                            onClick={() => handleViewModeChange("list")}
                            title="Vista en lista detallada"
                        >
                            <List className="h-4 w-4" />
                            <span className="hidden sm:inline">Lista</span>
                        </Button>
                    </div>

                    <CompanyDialog />
                </div>
            </div>

            {viewMode === "cards" ? (
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                    {filteredCompanies.map((company) => {
                        const activeWorkers = (company.members || []).filter((m) => m.isActive && m.role !== 'manager').length;
                        const activeManagers = (company.members || []).filter((m) => m.isActive && m.role === 'manager').length;
                        const taxesSummary = formatCompanyTaxesSummary(company.taxConfig);
                        const isManaged = Boolean(company.isManaged);
                        const isActive = company.isActive !== false;

                        return (
                            <Card 
                                key={company.id} 
                                className={`group hover:shadow-xl hover:ring-2 hover:ring-slate-900/10 transition-all duration-300 cursor-pointer overflow-hidden border-slate-200 ${!isActive ? "opacity-80 bg-slate-50/40" : "bg-white"}`}
                                onClick={() => router.push(`/admin/companies/${company.id}`)}
                            >
                                <CardHeader className="bg-slate-50/50 border-b border-slate-100 pb-4">
                                    <CardTitle className="flex items-center justify-between">
                                        <div className="space-y-1">
                                            <span className="text-lg font-bold text-slate-900 group-hover:text-slate-800 transition-colors block">
                                                {company.name}
                                            </span>
                                            <div className="flex items-center gap-1.5 pt-1">
                                                <Badge 
                                                    variant="outline"
                                                    className={`text-[10px] font-medium px-2 py-0.5 shadow-none ${isActive ? "bg-emerald-50 text-emerald-700 border-emerald-200/80" : "bg-rose-50/70 text-rose-700 border-rose-200/70"}`}
                                                >
                                                    <span className={`inline-block w-1.5 h-1.5 rounded-full mr-1.5 ${isActive ? "bg-emerald-500" : "bg-rose-400"}`} />
                                                    {isActive ? "Activa" : "Suspendida"}
                                                </Badge>
                                                <Badge 
                                                    variant="outline"
                                                    className={`text-[10px] font-medium px-2 py-0.5 shadow-none ${isManaged ? "bg-slate-900 text-slate-50 border-slate-900" : "bg-slate-50 text-slate-600 border-slate-200"}`}
                                                >
                                                    {isManaged ? "Gestionada" : "Autonoma"}
                                                </Badge>
                                            </div>
                                        </div>
                                        <div className="p-2 bg-white rounded-lg border border-slate-100 shadow-sm group-hover:bg-slate-100 group-hover:border-slate-200 transition-all">
                                            <Building2 className="h-5 w-5 text-slate-700" />
                                        </div>
                                    </CardTitle>
                                </CardHeader>
                                <CardContent className="pt-6 space-y-4">
                                    <div className="flex items-center justify-between p-3 bg-slate-50 rounded-xl border border-slate-100">
                                        <div className="space-y-1">
                                            <p className="text-[10px] uppercase tracking-wider font-semibold text-slate-500">Miembros Activos</p>
                                            <div className="flex items-center gap-3">
                                                <div className="flex items-center gap-1.5" title="Trabajadores">
                                                    <Users className="h-4 w-4 text-slate-400" />
                                                    <span className="text-sm font-bold text-slate-700">{activeWorkers}</span>
                                                </div>
                                                {activeManagers > 0 && (
                                                    <Badge 
                                                        variant="outline" 
                                                        className="px-1.5 py-0 h-5 text-[10px] bg-slate-100 text-slate-700 border-slate-200 shadow-none"
                                                    >
                                                        {activeManagers} Gestores
                                                    </Badge>
                                                )}
                                            </div>
                                        </div>
                                        <div className="h-8 w-[1px] bg-slate-200" />
                                        <div className="text-right max-w-[55%]">
                                            <p className="text-[10px] uppercase tracking-wider font-semibold text-slate-500">Impuestos</p>
                                            <div className="flex items-center justify-end gap-1 text-slate-800">
                                                <Wallet className="h-4 w-4 text-slate-500 shrink-0" />
                                                <span className="text-xs font-bold truncate" title={taxesSummary}>{taxesSummary}</span>
                                            </div>
                                        </div>
                                    </div>

                                    {canEditCompany && (
                                        <div className="pt-2 border-t border-slate-100 flex items-center justify-between" onClick={(e) => e.stopPropagation()}>
                                            <div className="flex items-center space-x-2">
                                                <Switch
                                                    checked={isManaged}
                                                    disabled={updateCompanyMutation.isPending}
                                                    onCheckedChange={(checked) => setPendingChange({ company, field: "isManaged", value: checked })}
                                                />
                                                <span className="text-xs text-slate-600 font-medium">Modo Gestionada</span>
                                            </div>
                                            <div className="flex items-center space-x-2">
                                                <Switch
                                                    checked={isActive}
                                                    disabled={updateCompanyMutation.isPending}
                                                    onCheckedChange={(checked) => setPendingChange({ company, field: "isActive", value: checked })}
                                                />
                                                <span className={`text-xs font-medium ${isActive ? "text-emerald-700" : "text-slate-500"}`}>
                                                    {isActive ? "Activa" : "Suspendida"}
                                                </span>
                                            </div>
                                        </div>
                                    )}

                                    <div className="flex items-center justify-between text-[11px] text-slate-400 font-medium pt-1">
                                        <span>Ver configuración completa</span>
                                    </div>
                                </CardContent>
                            </Card>
                        );
                    })}
                </div>
            ) : (
                <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm">
                    <div className="overflow-x-auto">
                        <table className="w-full text-left text-sm">
                            <thead className="bg-slate-50/80 border-b border-slate-200 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                                <tr>
                                    <th className="py-3.5 px-4">Empresa</th>
                                    <th className="py-3.5 px-4">Estado Operativo</th>
                                    <th className="py-3.5 px-4">Modo de Gestión</th>
                                    <th className="py-3.5 px-4">Miembros</th>
                                    <th className="py-3.5 px-4 text-center">Impuestos</th>
                                    <th className="py-3.5 px-4 text-right">Acciones</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                                {filteredCompanies.map((company) => {
                                    const activeWorkers = (company.members || []).filter((m) => m.isActive && m.role !== 'manager').length;
                                    const activeManagers = (company.members || []).filter((m) => m.isActive && m.role === 'manager').length;
                                    const taxesSummary = formatCompanyTaxesSummary(company.taxConfig);
                                    const isManaged = Boolean(company.isManaged);
                                    const isActive = company.isActive !== false;

                                    return (
                                        <tr
                                            key={company.id}
                                            onClick={() => router.push(`/admin/companies/${company.id}`)}
                                            className={`hover:bg-slate-50/80 cursor-pointer transition-colors group ${!isActive ? "bg-slate-50/40 opacity-75 hover:opacity-100" : ""}`}
                                        >
                                            <td className="py-3.5 px-4">
                                                <div className="flex items-center gap-3">
                                                    <div className="p-2 bg-slate-100 rounded-lg group-hover:bg-slate-200 transition-colors">
                                                        <Building2 className="h-4 w-4 text-slate-600 group-hover:text-slate-900" />
                                                    </div>
                                                    <div>
                                                        <div className="font-semibold text-slate-900 group-hover:text-slate-800 transition-colors">
                                                            {company.name}
                                                        </div>
                                                    </div>
                                                </div>
                                            </td>
                                            <td className="py-3.5 px-4" onClick={(e) => e.stopPropagation()}>
                                                <div className="flex items-center gap-2.5">
                                                    {canEditCompany && (
                                                        <Switch
                                                            checked={isActive}
                                                            disabled={updateCompanyMutation.isPending}
                                                            onCheckedChange={(checked) => setPendingChange({ company, field: "isActive", value: checked })}
                                                        />
                                                    )}
                                                    <Badge
                                                        variant="outline" 
                                                        className={`text-[11px] font-medium px-2 py-0.5 shadow-none ${isActive ? "bg-emerald-50 text-emerald-700 border-emerald-200/80" : "bg-rose-50/70 text-rose-700 border-rose-200/70"}`}
                                                    >
                                                        <span className={`inline-block w-1.5 h-1.5 rounded-full mr-1.5 ${isActive ? "bg-emerald-500" : "bg-rose-400"}`} />
                                                        {isActive ? "Activa" : "Suspendida"}
                                                    </Badge>
                                                </div>
                                            </td>
                                            <td className="py-3.5 px-4" onClick={(e) => e.stopPropagation()}>
                                                <div className="flex items-center gap-2.5">
                                                    {canEditCompany && (
                                                        <Switch
                                                            checked={isManaged}
                                                            disabled={updateCompanyMutation.isPending}
                                                            onCheckedChange={(checked) => setPendingChange({ company, field: "isManaged", value: checked })}
                                                        />
                                                    )}
                                                    <Badge
                                                        variant="outline" 
                                                        className={`text-[11px] font-medium px-2 py-0.5 shadow-none ${isManaged ? "bg-slate-900 text-slate-50 border-slate-900" : "bg-slate-50 text-slate-600 border-slate-200"}`}
                                                    >
                                                        {isManaged ? "Gestionada" : "Autonoma"}
                                                    </Badge>
                                                </div>
                                            </td>
                                            <td className="py-3.5 px-4">
                                                <div className="flex items-center gap-2">
                                                    <span className="font-semibold text-slate-700">{activeWorkers}</span>
                                                    <span className="text-xs text-slate-400">trabajadores</span>
                                                    {activeManagers > 0 && (
                                                        <Badge 
                                                            variant="outline" 
                                                            className="px-1.5 py-0 h-4 text-[10px] bg-slate-100 text-slate-700 border-slate-200 shadow-none ml-1"
                                                        >
                                                            {activeManagers} gestores
                                                        </Badge>
                                                    )}
                                                </div>
                                            </td>
                                            <td className="py-3.5 px-4 text-center">
                                                <span className="text-xs font-semibold text-slate-700" title={taxesSummary}>{taxesSummary}</span>
                                            </td>
                                            <td className="py-3.5 px-4 text-right">
                                                <div className="inline-flex items-center gap-1 text-xs font-semibold text-slate-900 hover:text-slate-700">
                                                    <span>Detalle</span>
                                                    <ChevronRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                                                </div>
                                            </td>
                                        </tr>
                                    );
                                })}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}

            {filteredCompanies.length === 0 && (
                <div className="py-20 text-center space-y-3 bg-slate-50 rounded-2xl border-2 border-dashed border-slate-200">
                    <Search className="h-10 w-10 text-slate-300 mx-auto" />
                    <div className="space-y-1">
                        <p className="text-slate-600 font-medium">No se encontraron empresas</p>
                        <p className="text-slate-400 text-sm">Prueba con otro término de búsqueda o crea una nueva empresa.</p>
                    </div>
                </div>
            )}

            <Dialog open={pendingChange !== null} onOpenChange={(open) => { if (!open) closePendingChange(); }}>
                <DialogContent variant="alert" className="sm:max-w-[425px]">
                    {pendingChange && (() => {
                        const info = describePendingChange(pendingChange);
                        return (
                            <>
                                <DialogHeader>
                                    <DialogTitle>{info.title}</DialogTitle>
                                    <DialogDescription>
                                        {pendingChange.company.name}. {info.description}
                                    </DialogDescription>
                                </DialogHeader>
                                {pendingChange.field === "isActive" && !pendingChange.value && (
                                    <div className="space-y-2">
                                        <Label htmlFor="suspend-reason">Motivo (opcional)</Label>
                                        <Textarea
                                            id="suspend-reason"
                                            maxLength={500}
                                            value={suspendReason}
                                            onChange={(e) => setSuspendReason(e.target.value)}
                                            placeholder="Se registra solo en la auditoria"
                                        />
                                    </div>
                                )}
                                <DialogFooter>
                                    <Button variant="outline" onClick={closePendingChange} disabled={updateCompanyMutation.isPending}>
                                        Cancelar
                                    </Button>
                                    <Button onClick={confirmPendingChange} disabled={updateCompanyMutation.isPending}>
                                        {info.confirm}
                                    </Button>
                                </DialogFooter>
                            </>
                        );
                    })()}
                </DialogContent>
            </Dialog>
        </div>
    );
}
