"use client";
export const dynamic = "force-dynamic";



import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { es } from "date-fns/locale";
import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import {
  type CalendarLog,
  WorkLogCalendar,
  type WorkLogCalendarView,
  workLogToEvent,
} from "@/components/work-log-calendar";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { WorkLogDetailsDialog } from "@/components/work-log/details-dialog";
import { WorkLogCard } from "@/components/work-log/work-log-card";
import { WorkLogDetailSheet } from "@/components/work-log/work-log-detail-sheet";
import { getWorkLogs } from "@/lib/api/v2/work-log-queries";
import { deleteWorkLog } from "@/lib/api/v2/work-logs";
import { getCompany } from "@/lib/api/companies";
import { getUserRates } from "@/lib/api/settings";
import type { WorkLog } from "@/lib/types";

import { useAuth } from "@/context/AuthContext";
import { UserCreateWorkLogDialog } from "@/components/work-log/user-dialog";
import { usePermissions } from "@/hooks/use-permissions";
import { useMobileLayout } from "@/hooks/use-mobile-layout";
import { CALENDAR_PAGE_KEYS, getCalendarViewPreference } from "@/lib/calendar-preferences";
import { getWorklogTypeLabel, hasActiveHoursWorklogType } from "@/lib/worklog-definitions";

const DESKTOP_VIEWS: WorkLogCalendarView[] = [
  "dayGridMonth",
  "timeGridWeek",
  "timeGridDay",
  "listWeek",
];

const MOBILE_VIEWS_WITH_HOURS: WorkLogCalendarView[] = [
  "dayGridMonth",
  "timeGridWeek",
  "timeGridDay",
  "listWeek",
];

const MOBILE_VIEWS_WITHOUT_HOURS: WorkLogCalendarView[] = [
  "dayGridMonth",
  "listWeek",
];

export default function CalendarPage() {
  const { user } = useAuth();
  const isMobile = useMobileLayout();
  const { confirm, confirmDialog } = useConfirm();
  const { canCreateWorkLog, role, isManaged } = usePermissions();
  const [selectedLogs, setSelectedLogs] = useState<any[]>([]);
  const [isDetailsOpen, setIsDetailsOpen] = useState(false);
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [selectedDate, setSelectedDate] = useState<Date | null>(null);
  const [selectedDay, setSelectedDay] = useState<Date>(() => new Date());
  const [desktopInitialView] = useState<WorkLogCalendarView>(() =>
    getCalendarViewPreference(CALENDAR_PAGE_KEYS.worker, DESKTOP_VIEWS, "dayGridMonth", {
      mobile: false,
    }),
  );
  const [mobileView, setMobileView] = useState<WorkLogCalendarView>(() =>
    getCalendarViewPreference(CALENDAR_PAGE_KEYS.worker, MOBILE_VIEWS_WITH_HOURS, "dayGridMonth", {
      mobile: true,
    }),
  );
  const [editingLog, setEditingLog] = useState<WorkLog | null>(null);
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const wantsNew = searchParams?.get("nuevo") === "1";

  // Boton "+" de la barra movil: abre el dialogo de alta una sola vez y limpia el parametro.
  useEffect(() => {
    if (!wantsNew || !canCreateWorkLog) return;
    setIsCreateOpen(true);
    // Sincrono: tiene que aplicarse antes de que el dialogo apile su entrada de historial (#743).
    window.history.replaceState(null, "", pathname);
  }, [wantsNew, canCreateWorkLog, pathname]);

  const { data: activeCompany = null } = useQuery({
    queryKey: ["company", user?.activeCompanyId],
    queryFn: () => getCompany(user!.activeCompanyId!),
    enabled: Boolean(user?.activeCompanyId),
  });

  // Fetch work logs
  const { data: workLogs = [], refetch: refetchWorkLogs } = useQuery({
    queryFn: () =>
      getWorkLogs(user?.activeCompanyId ? { companyId: user.activeCompanyId } : undefined),
    queryKey: ["workLogs", user?.activeCompanyId],
    enabled: Boolean(user?.activeCompanyId),
  });

  // Fetch user rates
  const { data: userRates = [] } = useQuery({
    queryFn: () => getUserRates(),
    queryKey: ["userRates"],
  });

  const hasActiveHours = useMemo(
    () => hasActiveHoursWorklogType(activeCompany?.worklogDefinitions),
    [activeCompany],
  );
  const mobileViews =
    activeCompany === null || hasActiveHours ? MOBILE_VIEWS_WITH_HOURS : MOBILE_VIEWS_WITHOUT_HOURS;

  useEffect(() => {
    if (activeCompany !== null && !hasActiveHours && mobileView === "timeGridDay") {
      setMobileView("dayGridMonth");
    }
  }, [activeCompany, hasActiveHours, mobileView]);

  const events = useMemo(
    () =>
      workLogs.map((log: WorkLog) =>
        workLogToEvent(log as unknown as CalendarLog, {
          typeLabel: getWorklogTypeLabel(activeCompany?.worklogDefinitions, log.type),
        }),
      ),
    [workLogs, activeCompany],
  );

  const selectedDayKey = format(selectedDay, "yyyy-MM-dd");
  const selectedDayLogs = useMemo(() => {
    return (workLogs as WorkLog[])
      .filter((log) => {
        const start = (log.startDate || log.date || "").slice(0, 10);
        const end = (log.endDate || start).slice(0, 10);
        if (!start) return false;
        return start <= selectedDayKey && selectedDayKey <= end;
      })
      .sort((a, b) => (a.startTime ?? "00:00").localeCompare(b.startTime ?? "00:00"));
  }, [workLogs, selectedDayKey]);

  const handleEventClick = (rawLog: unknown) => {
    const received = rawLog as { id?: string } | null;
    const found = workLogs.find((log: any) => log.id === received?.id) ?? received;
    if (found) {
      setSelectedLogs([found]);
      setIsDetailsOpen(true);
    }
  };

  const handleDateClick = ({ date }: { date: Date; allDay: boolean }) => {
    if (!canCreateWorkLog) return;
    // Mediodia local: el dialogo usa toISOString y a medianoche local retrocede un dia en husos positivos.
    setSelectedDate(new Date(date.getFullYear(), date.getMonth(), date.getDate(), 12));
    setIsCreateOpen(true);
  };

  const handleDeleteLog = async (log: WorkLog) => {
    if (!(await confirm({ title: "Eliminar turno", description: "¿Seguro que quieres eliminar este turno?" }))) return;
    try {
      await deleteWorkLog(log.id);
      refetchWorkLogs();
      setIsDetailsOpen(false);
    } catch (error) {
      console.error("Error deleting log", error);
    }
  };

  if (!user) return null;

  if (isMobile) {
    const rawDayTitle = format(selectedDay, "EEEE, d 'de' MMMM", { locale: es });
    const dayTitle = rawDayTitle.charAt(0).toUpperCase() + rawDayTitle.slice(1);
    const typeLabelOf = (log: WorkLog) =>
      getWorklogTypeLabel(activeCompany?.worklogDefinitions, log.type);

    return (
      // Issue #661: la vista de dia ocupa el alto libre, con o sin aviso push.
      <div className="flex flex-1 flex-col gap-4" data-fill-viewport={mobileView === "timeGridDay" ? true : undefined}>
        <div className="flex flex-col gap-1">
          <h1 className="text-xl font-bold tracking-tight text-slate-900">Calendario</h1>
          {!canCreateWorkLog && role === "worker" && isManaged && (
            <p className="text-xs text-muted-foreground">
              En esta empresa los turnos los registra el equipo gestor
            </p>
          )}
        </div>

        <div
          className={
            mobileView === "timeGridDay"
              ? "flex-1 min-h-[21rem] rounded-[14px] bg-white p-2 shadow-sm"
              : "rounded-[14px] bg-white p-2 shadow-sm"
          }
        >
          <WorkLogCalendar
            events={events}
            initialView={mobileView}
            views={mobileViews}
            persistenceKey={CALENDAR_PAGE_KEYS.worker}
            mobile
            selectedDate={selectedDayKey}
            onDaySelect={setSelectedDay}
            onEventClick={handleEventClick}
            onViewChange={setMobileView}
          />
        </div>

        {mobileView === "dayGridMonth" && (
          <section aria-label="Turnos del día" className="space-y-3">
            <div className="flex items-baseline justify-between gap-2">
              <h2 className="text-base font-semibold text-slate-900">{dayTitle}</h2>
              <span className="text-xs text-muted-foreground">
                {selectedDayLogs.length === 1 ? "1 turno" : `${selectedDayLogs.length} turnos`}
              </span>
            </div>

            {selectedDayLogs.length === 0 ? (
              <p className="rounded-[14px] bg-white p-4 text-sm text-muted-foreground shadow-sm">
                No hay turnos este día.
              </p>
            ) : (
              <div className="space-y-2">
                {selectedDayLogs.map((log) => (
                  <WorkLogCard
                    key={log.id}
                    log={log}
                    variant={isManaged ? "managed" : "autonomous"}
                    leading="time"
                    typeLabel={typeLabelOf(log)}
                    onSelect={(selected) => {
                      setSelectedLogs([selected]);
                      setIsDetailsOpen(true);
                    }}
                  />
                ))}
              </div>
            )}
          </section>
        )}

        <WorkLogDetailSheet
          log={(selectedLogs[0] as WorkLog) ?? null}
          open={isDetailsOpen}
          onOpenChange={setIsDetailsOpen}
          company={activeCompany}
          onEdit={(log) => {
            setIsDetailsOpen(false);
            setEditingLog(log);
          }}
          onDelete={handleDeleteLog}
        />

        {canCreateWorkLog && (
          <UserCreateWorkLogDialog
            open={isCreateOpen}
            onOpenChange={setIsCreateOpen}
            user={user}
            initialDate={selectedDate}
            onLogUpdate={() => refetchWorkLogs()}
          >
            <span className="hidden" />
          </UserCreateWorkLogDialog>
        )}

        {editingLog && (
          <UserCreateWorkLogDialog
            open={Boolean(editingLog)}
            onOpenChange={(open) => {
              if (!open) setEditingLog(null);
            }}
            user={user}
            logToEdit={editingLog}
            onLogUpdate={() => {
              setEditingLog(null);
              refetchWorkLogs();
            }}
          >
            <span className="hidden" />
          </UserCreateWorkLogDialog>
        )}
        {confirmDialog}
      </div>
    );
  }

  return (
    <div className="flex flex-1 flex-col gap-4 p-4 md:gap-8 md:p-8 h-full">
      <div className="flex items-center justify-between">
        <h1 className="font-semibold text-lg md:text-2xl">Calendario</h1>
        {canCreateWorkLog && <Button onClick={() => setIsCreateOpen(true)}>Añadir registro</Button>}
        {!canCreateWorkLog && role === 'worker' && isManaged && (
          <p className="text-sm text-muted-foreground italic">
            En esta empresa los turnos los registra el equipo gestor
          </p>
        )}
      </div>
      <div className="h-[calc(100dvh-15rem)] min-h-[28rem] md:h-[calc(100dvh-14rem)]">
        <WorkLogCalendar
          events={events}
          initialView={desktopInitialView}
          views={DESKTOP_VIEWS}
          persistenceKey={CALENDAR_PAGE_KEYS.worker}
          onEventClick={handleEventClick}
          onDateClick={handleDateClick}
        />
      </div>

      <WorkLogDetailsDialog
        open={isDetailsOpen}
        onOpenChange={setIsDetailsOpen}
        log={selectedLogs[0]}
        userSettings={
          selectedLogs[0]
            ? userRates.find((r: any) => r.companyId === selectedLogs[0].companyId) || null
            : null
        }
      />

      {canCreateWorkLog && (
        <UserCreateWorkLogDialog
          open={isCreateOpen}
          onOpenChange={setIsCreateOpen}
          user={user}
          initialDate={selectedDate}
          onLogUpdate={() => refetchWorkLogs()}
        >
          <span className="hidden" />
        </UserCreateWorkLogDialog>
      )}
    </div>
  );
}
