"use client";

import { useCallback, useMemo, useState } from "react";
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { addHours, format } from "date-fns";
import { getCompaniesDetailed } from "@/lib/api/companies";
import { isForbiddenError } from "@/lib/api";
import { getDailyReport } from "@/lib/api/v2/daily-report";
import { deleteWorkLog } from "@/lib/api/v2/work-logs";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { Badge } from "@/components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { WorkLogDetailsDialog } from "@/components/work-log/details-dialog";
import { ManagerAddWorkLogDialog } from "@/components/work-log/manager-add-log-dialog";
import { WorkLogCalendar, colorForMember, workLogToEvent } from "@/components/work-log-calendar";
import type { CalendarLog } from "@/components/work-log-calendar";
import { useToast } from "@/hooks/use-toast";
import { CALENDAR_PAGE_KEYS } from "@/lib/calendar-preferences";
import type { DailyReportLog, DailyReportWorkType, WorkLog } from "@/lib/types";

type CreateLogState = { open: boolean; data?: Partial<WorkLog> };

const VIEWS: Array<"timeGridDay"> = ["timeGridDay"];

function toCalendarLog(log: DailyReportLog): CalendarLog {
    return {
        id: log.id,
        userId: log.userId,
        companyId: log.companyId,
        type: log.type,
        date: null,
        startDate: log.startDate,
        endDate: log.endDate,
        startTime: log.startTime,
        endTime: log.endTime,
        description: log.description,
        notes: null,
    };
}

export default function DailyReportPageClient() {
    const queryClient = useQueryClient();
    const { toast } = useToast();
    const { confirm, confirmDialog } = useConfirm();
    const [dateKey, setDateKey] = useState<string>(format(new Date(), "yyyy-MM-dd"));
    const [selectedLog, setSelectedLog] = useState<WorkLog | null>(null);
    const [createLogState, setCreateLogState] = useState<CreateLogState>({ open: false });
    const [selectedCompanyId, setSelectedCompanyId] = useState<string>("");

    // Lista de empresas (selector y nombres)
    const { data: companies = [], isLoading: loadingCompanies } = useQuery({
        queryFn: () => getCompaniesDetailed({ asAdmin: true }),
        queryKey: ["companies-detailed-admin"],
    });

    // Empresa activa: la elegida o, por defecto, la primera de la lista
    const activeCompanyId = selectedCompanyId || companies[0]?.id || "";
    const activeCompany = companies.find((c) => c.id === activeCompanyId);

    // Parte diario de la empresa activa (miembros, tipos de turno y turnos del día)
    const {
        data: dailyReport,
        isLoading: loadingReport,
        isError,
        error,
    } = useQuery({
        queryFn: () => getDailyReport(activeCompanyId, dateKey),
        queryKey: ["daily-report", activeCompanyId, dateKey],
        enabled: !!activeCompanyId,
        placeholderData: keepPreviousData,
        retry: false,
    });

    const workTypes: Record<string, DailyReportWorkType> = dailyReport?.workTypes ?? {};
    const members = useMemo(() => dailyReport?.members ?? [], [dailyReport]);
    const logs = useMemo(() => dailyReport?.logs ?? [], [dailyReport]);

    const companyUsers = useMemo(
        () => members.map((m) => ({ id: m.userId, firstName: m.firstName, lastName: m.lastName })),
        [members],
    );

    const events = useMemo(() => {
        const orderedIds = members.map((m) => m.userId);
        return logs.map((log) => {
            const member = members.find((m) => m.userId === log.userId);
            const name = [member?.firstName, member?.lastName].filter(Boolean).join(" ") || "Sin nombre";
            return workLogToEvent(toCalendarLog(log), {
                title: `${name}: ${log.description || log.type}`,
                color: colorForMember(log.userId, orderedIds),
            });
        });
    }, [logs, members]);

    const handleRangeChange = useCallback(({ start }: { start: Date; end: Date }) => {
        setDateKey(format(start, "yyyy-MM-dd"));
    }, []);

    const handleEventClick = useCallback(
        (calendarLog: unknown) => {
            const id = (calendarLog as CalendarLog | undefined)?.id;
            const original = logs.find((l) => l.id === id);
            if (original) setSelectedLog(original as unknown as WorkLog);
        },
        [logs],
    );

    const handleDateClick = useCallback(
        ({ date, allDay }: { date: Date; allDay: boolean }) => {
            setCreateLogState({
                open: true,
                data: {
                    userId: "",
                    companyId: activeCompanyId,
                    date: format(date, "yyyy-MM-dd"),
                    ...(allDay
                        ? {}
                        : { startTime: format(date, "HH:mm"), endTime: format(addHours(date, 1), "HH:mm") }),
                    type: "particular",
                },
            });
        },
        [activeCompanyId],
    );

    const handleDelete = async (log: WorkLog) => {
        const confirmed = await confirm({
            title: "Eliminar registro",
            description: "¿Seguro que quieres eliminar este registro de trabajo?",
        });
        if (!confirmed) return;
        try {
            await deleteWorkLog(log.id);
            toast({ title: "Éxito", description: "Registro eliminado correctamente." });
            setSelectedLog(null);
            queryClient.invalidateQueries({ queryKey: ["daily-report"] });
        } catch (error) {
            console.error("Error al eliminar el registro de trabajo:", error);
            toast({ title: "Error", description: "No se pudo eliminar el registro.", variant: "destructive" });
        }
    };

    if (loadingCompanies) return <div className="p-8">Cargando...</div>;

    return (
        <div className="space-y-6">
            <div>
                <h1 className="text-2xl font-bold">Parte diario</h1>
                <p className="text-muted-foreground text-sm">Resumen de la actividad por empresa.</p>
            </div>

            {companies.length > 0 ? (
                <div className="flex flex-wrap items-center gap-4">
                    <Select value={activeCompanyId} onValueChange={setSelectedCompanyId}>
                        <SelectTrigger className="w-[280px]">
                            <SelectValue placeholder="Selecciona una empresa" />
                        </SelectTrigger>
                        <SelectContent>
                            {companies.map((c) => (
                                <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>
                            ))}
                        </SelectContent>
                    </Select>
                    <Badge variant="outline">{members.length} usuarios</Badge>
                    <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => setCreateLogState({ open: true, data: { companyId: activeCompanyId, userId: "", date: dateKey } })}
                    >
                        Añadir registro
                    </Button>
                </div>
            ) : (
                <div className="text-center py-12 text-muted-foreground border rounded bg-slate-50">
                    No hay empresas disponibles.
                </div>
            )}

            {activeCompanyId && (
                <div className="space-y-4">
                    <h2 className="text-xl font-semibold">{activeCompany?.name}</h2>
                    {loadingReport ? <div className="text-sm text-muted-foreground">Cargando parte...</div> : null}
                    {isError ? (
                        <p role="alert" className="text-sm text-destructive">
                            {isForbiddenError(error)
                                ? "El módulo Parte diario no está activo para esta empresa"
                                : "No se pudo cargar el parte diario. Inténtalo de nuevo más tarde."}
                        </p>
                    ) : (
                        <div className="h-[calc(100dvh-15rem)] min-h-[28rem] md:h-[calc(100dvh-14rem)]">
                            <WorkLogCalendar
                                events={events}
                                initialView="timeGridDay"
                                views={VIEWS}
                                persistenceKey={CALENDAR_PAGE_KEYS.adminDailyReports}
                                onEventClick={handleEventClick}
                                onDateClick={handleDateClick}
                                onRangeChange={handleRangeChange}
                            />
                        </div>
                    )}
                </div>
            )}

            <WorkLogDetailsDialog
                log={selectedLog}
                open={!!selectedLog}
                onOpenChange={(open) => !open && setSelectedLog(null)}
                userSettings={null}
                onDelete={handleDelete}
            />

            <ManagerAddWorkLogDialog
                open={createLogState.open}
                onOpenChange={(open) => setCreateLogState((prev) => ({ ...prev, open }))}
                initialData={createLogState.data}
                companyId={activeCompanyId}
                companyName={activeCompany?.name || "Empresa"}
                worklogDefinitions={workTypes}
                users={companyUsers}
                onSuccess={() => {
                    queryClient.invalidateQueries({ queryKey: ["daily-report"] });
                    setCreateLogState({ open: false });
                }}
            >
                <span className="hidden" />
            </ManagerAddWorkLogDialog>
            {confirmDialog}
        </div>
    );
}
