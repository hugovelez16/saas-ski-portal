"use client";
export const dynamic = "force-dynamic";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { addHours, format, startOfDay } from "date-fns";
import { getWorklogTypeLabel } from "@/lib/worklog-definitions";
import { useMemo, useState, useEffect, useCallback } from "react";
import { usePathname, useSearchParams } from "next/navigation";
import { usePermissions } from "@/hooks/use-permissions";
import { cn } from "@/lib/utils";
import {
    type CalendarLog,
    WorkLogCalendar,
    canSeeAmounts,
    colorForMember,
    workLogToEvent,
} from "@/components/work-log-calendar";
import { DayTimeline, type DayTimelineSlotClick } from "@/components/work-log-calendar/day-timeline";
import { MemberLegend } from "./member-legend";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Label } from "@/components/ui/label";
import { WorkLogDetailsDialog } from "@/components/work-log/details-dialog";
import { ManagerAddWorkLogDialog } from "@/components/work-log/manager-add-log-dialog";
import { getAllWorkLogs } from "@/lib/api/v2/work-log-queries";
import { deleteWorkLog } from "@/lib/api/v2/work-logs";
import { getCompaniesDetailed, getMyCompanies } from "@/lib/api/companies";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/hooks/use-toast";
import {
    CALENDAR_PAGE_KEYS,
    getCalendarViewPreference,
    setCalendarViewPreference,
} from "@/lib/calendar-preferences";
import { mapMemberToLegacyRate } from "@/lib/utils/rates";
import { Calendar as CalendarIcon, Users, Building2, Loader2 } from "lucide-react";

type ManagerCalendarView = "day" | "timeGridWeek" | "dayGridMonth" | "listMonth";
const MANAGER_VIEWS: readonly ManagerCalendarView[] = ["day", "timeGridWeek", "dayGridMonth", "listMonth"];

export default function ManagerCalendarPage() {
    const queryClient = useQueryClient();
    const { user: currentUser } = useAuth();
    const { toast } = useToast();
    const { confirm, confirmDialog } = useConfirm();
    const pathname = usePathname();
    const searchParams = useSearchParams();
    const { canCreateWorkLog, role } = usePermissions();
    const wantsNew = searchParams?.get("nuevo") === "1";

    const [activeView, setActiveView] = useState<ManagerCalendarView>(() =>
        getCalendarViewPreference(CALENDAR_PAGE_KEYS.manager, MANAGER_VIEWS, "day"),
    );

    const handleSelectView = (view: ManagerCalendarView) => {
        setActiveView(view);
        setCalendarViewPreference(CALENDAR_PAGE_KEYS.manager, view);
    };
    const [selectedDay, setSelectedDay] = useState<Date>(() => startOfDay(new Date()));
    const [selectedLogs, setSelectedLogs] = useState<any[]>([]);
    const [isDetailsOpen, setIsDetailsOpen] = useState(false);
    const [isCreateOpen, setIsCreateOpen] = useState(false);
    const [logToEdit, setLogToEdit] = useState<any>(null);
    const [selectedDate, setSelectedDate] = useState<Date | null>(null);
    const [selectedAllDay, setSelectedAllDay] = useState(true);
    const [selectedUserIdForCreate, setSelectedUserIdForCreate] = useState<string | null>(null);
    const [selectedUserIdFilter, setSelectedUserIdFilter] = useState<string>("all");

    // 1. Fetch My Managed Companies
    const { isLoading: loadingMyCompanies } = useQuery({
        queryFn: getMyCompanies,
        queryKey: ["myCompanies"],
    });

    const selectedCompanyId = currentUser?.activeCompanyId || null;

    // Fetch detailed companies to get members list and definitions
    const { data: companiesDetailed = [], isLoading: loadingDetailed } = useQuery({
        queryFn: getCompaniesDetailed,
        queryKey: ["companiesDetailed"],
    });

    const selectedCompany = useMemo(() => {
        return companiesDetailed.find((c: any) => c.id === selectedCompanyId);
    }, [companiesDetailed, selectedCompanyId]);

    // Rango visible del calendario (lo notifica FullCalendar); null hasta el primer render de vistas FullCalendar
    const [fcVisibleRange, setFcVisibleRange] = useState<{ startDate: string; endDate: string } | null>(null);
    const handleRangeChange = useCallback(({ start, end }: { start: Date; end: Date }) => {
        setFcVisibleRange({ startDate: format(start, "yyyy-MM-dd"), endDate: format(end, "yyyy-MM-dd") });
    }, []);

    const visibleRange = useMemo(() => {
        if (activeView === "day") {
            const dayKey = format(selectedDay, "yyyy-MM-dd");
            return { startDate: dayKey, endDate: dayKey };
        }
        return fcVisibleRange;
    }, [activeView, selectedDay, fcVisibleRange]);

    // Filas del rango visible de la empresa seleccionada
    const { data: workLogs = [], isLoading: loadingLogs, refetch: refetchWorkLogs } = useQuery({
        queryFn: () => getAllWorkLogs({
            companyId: selectedCompanyId || undefined,
            startDate: visibleRange?.startDate,
            endDate: visibleRange?.endDate,
        }),
        queryKey: ["workLogs", "manager-calendar", selectedCompanyId, visibleRange?.startDate, visibleRange?.endDate],
        enabled: !!selectedCompanyId && !!visibleRange,
    });

    // Extract members for filtering dropdown
    const companyMembers = useMemo(() => {
        if (!selectedCompany) return [];
        return selectedCompany.members.map((m: any) => ({
            ...m.user,
            relationRole: m.role,
            relationIsActive: m.isActive
        }));
    }, [selectedCompany]);

    // Orden estable por id para que cada monitor conserve su color
    const orderedMemberIds = useMemo(
        () => companyMembers.map((m: any) => m.id as string).sort(),
        [companyMembers],
    );

    // Format events for calendar
    const events = useMemo(() => {
        let list = [...workLogs];

        // Apply local filter by user
        if (selectedUserIdFilter && selectedUserIdFilter !== "all") {
            list = list.filter((log: any) => log.userId === selectedUserIdFilter);
        }

        return list.map((log: any) => {
            const member = selectedCompany?.members.find((m: any) => m.userId === log.userId);
            const userName = member ? `${member.user?.firstName} ${member.user?.lastName}` : "Desconocido";
            const typeLabel = getWorklogTypeLabel(selectedCompany?.worklogDefinitions, log.type);
            return workLogToEvent(log as CalendarLog, {
                title: `${userName}: ${log.description || typeLabel}`,
                typeLabel,
                color: colorForMember(log.userId, orderedMemberIds),
                monitorName: userName,
            });
        });
    }, [workLogs, selectedCompany, selectedUserIdFilter, orderedMemberIds]);

    const legendMembers = useMemo(
        () =>
            companyMembers.map((m: any) => ({
                id: m.id as string,
                name: `${m.firstName ?? ""} ${m.lastName ?? ""}`.trim() || "Sin nombre",
                color: colorForMember(m.id, orderedMemberIds),
            })),
        [companyMembers, orderedMemberIds],
    );

    const handleEventClick = (rawLog: unknown) => {
        const received = rawLog as { id?: string } | null;
        const found = workLogs.find((log: any) => log.id === received?.id) ?? received;
        if (found) {
            setSelectedLogs([found]);
            setIsDetailsOpen(true);
        }
    };

    const handleDateClick = ({ date, allDay }: { date: Date; allDay: boolean }) => {
        setSelectedUserIdForCreate(null);
        setSelectedDate(date);
        setSelectedAllDay(allDay);
        setIsCreateOpen(true);
    };

    const handleSlotClick = ({ userId, date, allDay }: DayTimelineSlotClick) => {
        setSelectedUserIdForCreate(userId);
        setSelectedDate(date);
        setSelectedAllDay(allDay);
        setIsCreateOpen(true);
    };

    const createInitialData = useMemo(() => {
        if (!selectedDate) return undefined;
        const day = format(selectedDate, "yyyy-MM-dd");
        const data: Record<string, string> = { startDate: day, date: day };
        if (selectedUserIdForCreate) {
            data.userId = selectedUserIdForCreate;
        }
        if (!selectedAllDay) {
            data.startTime = format(selectedDate, "HH:mm");
            data.endTime = format(addHours(selectedDate, 1), "HH:mm");
        }
        return data;
    }, [selectedDate, selectedAllDay, selectedUserIdForCreate]);

    // Boton "+" de la barra movil: abre el dialogo de alta una sola vez y limpia el parametro.
    useEffect(() => {
        if (!wantsNew || !canCreateWorkLog) return;
        setSelectedUserIdForCreate(null);
        setSelectedDate(null);
        setIsCreateOpen(true);
        // Sincrono: tiene que aplicarse antes de que el dialogo apile su entrada de historial (#743).
        window.history.replaceState(null, "", pathname);
    }, [wantsNew, canCreateWorkLog, pathname]);

    // Reset user filter if company changes
    useEffect(() => {
        setSelectedUserIdFilter("all");
    }, [selectedCompanyId]);

    if (loadingMyCompanies || loadingDetailed) {
        return (
            <div className="flex flex-1 items-center justify-center text-muted-foreground p-8">
                <Loader2 className="mr-2 h-6 w-6 animate-spin text-indigo-600" />
                Cargando datos del calendario...
            </div>
        );
    }

    if (!selectedCompanyId) {
        return (
            <div className="flex flex-1 flex-col items-center justify-center p-8 text-center text-muted-foreground">
                <Building2 className="h-12 w-12 mb-4 opacity-20" />
                <p className="font-semibold text-lg">Sin empresa seleccionada</p>
                <p className="text-sm">Por favor, selecciona una empresa para acceder al calendario.</p>
            </div>
        );
    }

    // Issue #643: en movil la vista de dia ocupa el alto disponible sin desplazar la pagina.
    const isDayView = activeView === "day";

    return (
        <div
            data-fill-viewport={isDayView ? true : undefined}
            className={cn(
                "flex flex-1 min-w-0 flex-col h-full bg-slate-50/30 dark:bg-slate-950/20 md:gap-8 md:p-8",
                isDayView ? "gap-3 p-0" : "gap-4 p-4",
            )}
        >
            {/* Header */}
            <div className={cn("flex flex-col sm:flex-row sm:items-center justify-between", isDayView ? "gap-3 md:gap-4" : "gap-4")}>
                <div>
                    <h1
                        className={cn(
                            "font-bold tracking-tight text-slate-900 dark:text-slate-100 flex items-center gap-2",
                            isDayView ? "text-xl md:text-3xl" : "text-3xl",
                        )}
                    >
                        <CalendarIcon className={cn("text-indigo-600", isDayView ? "h-5 w-5 md:h-7 md:w-7" : "h-7 w-7")} />
                        Calendario de Equipo
                    </h1>
                    <p className={cn("text-muted-foreground text-sm", isDayView && "hidden md:block")}>Parte diario y calendario del equipo</p>
                </div>

                <div className={cn("flex sm:flex-row sm:items-center gap-2 sm:gap-4", isDayView ? "flex-row items-center" : "flex-col items-stretch")}>
                    {/* User Filter Dropdown */}
                    <div className={cn("flex items-center gap-2", isDayView ? "min-w-0 flex-1 md:flex-initial md:min-w-[200px]" : "min-w-[200px]")}>
                        <Label
                            htmlFor="user-filter"
                            className={cn(
                                "text-xs font-bold text-muted-foreground uppercase whitespace-nowrap",
                                isDayView && "sr-only md:not-sr-only md:whitespace-nowrap",
                            )}
                        >
                            Miembro:
                        </Label>
                        <Select value={selectedUserIdFilter} onValueChange={setSelectedUserIdFilter}>
                            <SelectTrigger id="user-filter" className="h-9 bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800">
                                <SelectValue placeholder="Filtrar por miembro" />
                            </SelectTrigger>
                            <SelectContent>
                                <SelectItem value="all">Todos los miembros</SelectItem>
                                {companyMembers.map((m: any) => (
                                    <SelectItem key={m.id} value={m.id}>
                                        <span data-sensitive>{m.firstName} {m.lastName}</span>
                                    </SelectItem>
                                ))}
                            </SelectContent>
                        </Select>
                    </div>

                    {canCreateWorkLog && (
                        <Button onClick={() => { setSelectedUserIdForCreate(null); setSelectedDate(null); setIsCreateOpen(true); }} className="bg-indigo-600 hover:bg-indigo-700 shadow-md">
                            Añadir Registro
                        </Button>
                    )}
                </div>
            </div>

            {/* Calendar Grid */}
            <div
                className={cn(
                    "flex flex-col min-w-0 overflow-hidden bg-white dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-xl shadow-sm",
                    isDayView
                        ? "flex-1 min-h-[21rem] p-2 md:flex-none md:h-[calc(100dvh-17rem)] md:min-h-[32rem] md:p-4"
                        : "h-[calc(100dvh-18rem)] min-h-[32rem] p-4 md:h-[calc(100dvh-17rem)]",
                )}
            >
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <MemberLegend members={legendMembers} selectedId={selectedUserIdFilter} onSelect={setSelectedUserIdFilter} />
                    <div className="inline-flex rounded-md border border-slate-200 bg-slate-50 p-0.5" role="group" aria-label="Vistas del calendario">
                        {(
                            [
                                { id: "day", label: "Día" },
                                { id: "timeGridWeek", label: "Semana" },
                                { id: "dayGridMonth", label: "Mes" },
                                { id: "listMonth", label: "Lista" },
                            ] as const
                        ).map((view) => (
                            <Button
                                key={view.id}
                                type="button"
                                size="sm"
                                variant="ghost"
                                onClick={() => handleSelectView(view.id)}
                                aria-pressed={activeView === view.id}
                                className={cn(
                                    "h-8 px-3 text-xs font-medium",
                                    activeView === view.id
                                        ? "bg-slate-900 text-slate-50 hover:bg-slate-800 hover:text-slate-50"
                                        : "text-slate-600 hover:bg-slate-200/60 hover:text-slate-900",
                                )}
                            >
                                {view.label}
                            </Button>
                        ))}
                    </div>
                </div>
                {/* contain:size: en movil, muchas filas desplazan la rejilla y no la pagina (#643) */}
                <div className={cn("flex-1 min-h-0 min-w-0", isDayView && "max-md:[contain:size]")}>
                    {activeView === "day" ? (
                        <DayTimeline
                            date={selectedDay}
                            members={companyMembers}
                            logs={workLogs}
                            worklogDefinitions={selectedCompany?.worklogDefinitions}
                            viewer={{ userId: currentUser?.id ?? "", role }}
                            selectedMemberId={selectedUserIdFilter}
                            orderedMemberIds={orderedMemberIds}
                            onDateChange={setSelectedDay}
                            onEventClick={handleEventClick}
                            onSlotClick={handleSlotClick}
                        />
                    ) : (
                        <WorkLogCalendar
                            key={activeView}
                            events={events}
                            initialView={activeView}
                            views={["timeGridWeek", "dayGridMonth", "listMonth"]}
                            showViewButtons={false}
                            onEventClick={handleEventClick}
                            onDateClick={handleDateClick}
                            onRangeChange={handleRangeChange}
                            showAmounts={canSeeAmounts({ userId: currentUser?.id ?? "", role })}
                            className="work-log-calendar--week-wide"
                        />
                    )}
                </div>
            </div>

            {/* Event Details Dialog */}
            <WorkLogDetailsDialog
                open={isDetailsOpen}
                onOpenChange={setIsDetailsOpen}
                log={selectedLogs[0]}
                userSettings={
                    selectedLogs[0] && selectedCompany?.members
                        ? (() => {
                            const m = selectedCompany.members.find((m: any) => m.userId === selectedLogs[0].userId);
                            return m ? mapMemberToLegacyRate(m) : null;
                          })()
                        : null
                }
                onEdit={(log) => {
                    setIsDetailsOpen(false);
                    setLogToEdit(log);
                    setIsCreateOpen(true);
                }}
                onDelete={async (log) => {
                    const confirmed = await confirm({
                        title: "Eliminar registro",
                        description: "¿Estás seguro de que deseas eliminar este registro de trabajo?",
                    });
                    if (confirmed) {
                        try {
                            await deleteWorkLog(log.id);
                            toast({ title: "Éxito", description: "Registro eliminado correctamente." });
                            setIsDetailsOpen(false);
                            refetchWorkLogs();
                            queryClient.invalidateQueries({ queryKey: ["work-logs-daily-manager"] });
                        } catch (error) {
                            console.error("Error deleting work log:", error);
                            toast({ variant: "destructive", title: "Error", description: "No se pudo eliminar el registro." });
                        }
                    }
                }}
            />

            {/* Add/Edit Log Dialog */}
            <ManagerAddWorkLogDialog
                open={isCreateOpen}
                onOpenChange={(open) => {
                    setIsCreateOpen(open);
                    if (!open) {
                        setLogToEdit(null);
                        setSelectedDate(null);
                        setSelectedUserIdForCreate(null);
                    }
                }}
                companyId={selectedCompanyId}
                companyName={selectedCompany?.name || "Empresa"}
                worklogDefinitions={selectedCompany?.worklogDefinitions}
                users={companyMembers}
                initialData={logToEdit || createInitialData}
                onSuccess={() => {
                    refetchWorkLogs();
                    queryClient.invalidateQueries({ queryKey: ["work-logs-daily-manager"] });
                    setLogToEdit(null);
                    setSelectedDate(null);
                    setSelectedUserIdForCreate(null);
                }}
            >
                <span className="hidden" />
            </ManagerAddWorkLogDialog>
            {confirmDialog}
        </div>
    );
}
