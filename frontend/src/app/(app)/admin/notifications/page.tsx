"use client";
export const dynamic = "force-dynamic";

import { useEffect, useState } from "react";
import { useNavRouter } from "@/hooks/use-nav-router";
import { useQuery } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { getCompaniesDetailed } from "@/lib/api/companies";
import { getNotificationStats } from "@/lib/api/v2/notification-stats";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

interface CounterProps {
    label: string;
    value: number | string;
    help?: string;
}

function Counter({ label, value, help }: CounterProps) {
    return (
        <div className="rounded-md border p-4">
            <p className="text-sm text-muted-foreground">{label}</p>
            <p className="text-2xl font-bold">{value}</p>
            {help && <p className="text-xs text-muted-foreground">{help}</p>}
        </div>
    );
}

export default function NotificationStatsPage() {
    const router = useNavRouter();
    const { user, loading } = useAuth();

    const isPlatformAdmin = Boolean(user?.role === "admin" || user?.isPlatformAdmin);

    // Empresa seleccionada por el usuario; vacio significa la primera de la lista.
    const [selectedCompanyId, setSelectedCompanyId] = useState("");
    /** YYYY-MM-DD */
    const [fromDate, setFromDate] = useState("");
    /** YYYY-MM-DD */
    const [toDate, setToDate] = useState("");

    const { data: companies = [] } = useQuery({
        queryKey: ["companiesDetailed"],
        queryFn: () => getCompaniesDetailed({ asAdmin: true }),
        enabled: isPlatformAdmin,
    });

    const companyId = selectedCompanyId || companies[0]?.id || "";
    const rangeInvalid = Boolean(fromDate && toDate && fromDate > toDate);

    const { data: stats, isLoading, isError } = useQuery({
        queryKey: ["notification-stats", companyId, fromDate, toDate],
        queryFn: () =>
            getNotificationStats(companyId, {
                from: fromDate || undefined,
                to: toDate || undefined,
            }),
        enabled: isPlatformAdmin && Boolean(companyId) && !rangeInvalid,
    });

    useEffect(() => {
        if (!loading && user && !isPlatformAdmin) {
            router.replace("/dashboard");
        }
    }, [loading, user, isPlatformAdmin, router]);

    if (!isPlatformAdmin) return null;

    const attempted = (stats?.sent ?? 0) + (stats?.failed ?? 0);
    const deliveryRate = attempted > 0 ? `${Math.round(((stats?.sent ?? 0) / attempted) * 100)}%` : "Sin datos";
    const byKindEntries = Object.entries(stats?.byKind ?? {});
    const periodEmpty =
        stats !== undefined &&
        stats.sent === 0 &&
        stats.failed === 0 &&
        stats.discarded === 0 &&
        stats.pending === 0 &&
        stats.subscriptions.active === 0 &&
        stats.subscriptions.disabled === 0;

    return (
        <div className="space-y-6">
            <div>
                <h1 className="flex items-center gap-2 text-2xl font-bold">
                    <Bell className="h-6 w-6" />
                    Notificaciones
                </h1>
                <p className="text-sm text-muted-foreground">Contadores de envío y suscripciones push por empresa.</p>
            </div>

            <Card>
                <CardContent className="grid grid-cols-1 gap-4 pt-6 md:grid-cols-2 xl:grid-cols-3">
                    <div className="space-y-1">
                        <Label>Empresa</Label>
                        <Select
                            value={companyId}
                            onValueChange={(v) => setSelectedCompanyId(v)}
                        >
                            <SelectTrigger>
                                <SelectValue placeholder="Selecciona una empresa" />
                            </SelectTrigger>
                            <SelectContent>
                                {companies.map((c) => (
                                    <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>
                                ))}
                            </SelectContent>
                        </Select>
                    </div>

                    <div className="space-y-1">
                        <Label htmlFor="notif-from">Desde</Label>
                        <Input
                            id="notif-from"
                            type="date"
                            value={fromDate}
                            onChange={(e) => setFromDate(e.target.value)}
                        />
                    </div>

                    <div className="space-y-1">
                        <Label htmlFor="notif-to">Hasta</Label>
                        <Input
                            id="notif-to"
                            type="date"
                            value={toDate}
                            onChange={(e) => setToDate(e.target.value)}
                        />
                    </div>

                    {rangeInvalid && (
                        <p className="text-sm text-red-600 md:col-span-2 xl:col-span-3">
                            La fecha inicial no puede ser posterior a la final.
                        </p>
                    )}
                </CardContent>
            </Card>

            <Card>
                <CardContent className="space-y-6 pt-6">
                    {isLoading && <p className="text-sm text-muted-foreground">Cargando contadores...</p>}
                    {isError && <p className="text-sm text-red-600">No se pudieron cargar los contadores</p>}

                    {stats && !isError && (
                        <>
                            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
                                <Counter label="Enviadas" value={stats.sent} />
                                <Counter label="Fallidas" value={stats.failed} />
                                <Counter label="Descartadas" value={stats.discarded} />
                                <Counter label="Pendientes" value={stats.pending} />
                            </div>

                            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
                                <div className="rounded-md border p-4">
                                    <p className="text-sm text-muted-foreground">Tasa de entrega</p>
                                    <p className="text-2xl font-bold">{deliveryRate}</p>
                                </div>
                                <Counter label="Suscripciones activas" value={stats.subscriptions.active} />
                                <Counter label="Suscripciones deshabilitadas" value={stats.subscriptions.disabled} />
                                <Counter
                                    label="Miembros con avisos activos"
                                    value={`${stats.membersWithActivePush} de ${stats.activeMembers}`}
                                    help="Miembros con los avisos activados y al menos un dispositivo suscrito. Se distingue de Suscripciones activas, que cuenta dispositivos aunque su miembro no tenga los avisos activados."
                                />
                            </div>

                            {periodEmpty && (
                                <p className="text-sm text-muted-foreground">Sin notificaciones en el periodo</p>
                            )}

                            <div className="overflow-x-auto">
                                <table className="w-full text-left text-sm">
                                    <thead className="border-b text-slate-500">
                                        <tr>
                                            <th className="px-3 py-2 font-medium">Tipo</th>
                                            <th className="px-3 py-2 font-medium">Correctas</th>
                                            <th className="px-3 py-2 font-medium">Con error</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {byKindEntries.length === 0 && (
                                            <tr>
                                                <td colSpan={3} className="px-3 py-6 text-center text-muted-foreground">
                                                    Sin desglose por tipo.
                                                </td>
                                            </tr>
                                        )}
                                        {byKindEntries.map(([kind, counts]) => (
                                            <tr key={kind} className="border-b">
                                                <td className="px-3 py-2">{kind}</td>
                                                <td className="px-3 py-2">{counts.sent}</td>
                                                <td className="px-3 py-2">{counts.failed}</td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        </>
                    )}
                </CardContent>
            </Card>
        </div>
    );
}
