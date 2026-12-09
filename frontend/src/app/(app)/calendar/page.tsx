"use client";
export const dynamic = "force-dynamic";



import { useQuery } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import {
  type CalendarLog,
  WorkLogCalendar,
  workLogToEvent,
} from "@/components/work-log-calendar";
import { Button } from "@/components/ui/button";
import { WorkLogDetailsDialog } from "@/components/work-log/details-dialog";
import { getWorkLogs } from "@/lib/api/v2/work-log-queries";
import { getUserRates } from "@/lib/api/settings";

import { useAuth } from "@/context/AuthContext";
import { UserCreateWorkLogDialog } from "@/components/work-log/user-dialog";
import { usePermissions } from "@/hooks/use-permissions";

export default function CalendarPage() {
  const router = useRouter();
  const { user } = useAuth();
  const { canCreateWorkLog, role, isManaged } = usePermissions();
  const [selectedLogs, setSelectedLogs] = useState<any[]>([]);
  const [isDetailsOpen, setIsDetailsOpen] = useState(false);
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [selectedDate, setSelectedDate] = useState<Date | null>(null);
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const wantsNew = searchParams?.get("nuevo") === "1";

  // Boton "+" de la barra movil: abre el dialogo de alta una sola vez y limpia el parametro.
  useEffect(() => {
    if (!wantsNew || !canCreateWorkLog) return;
    setIsCreateOpen(true);
    router.replace(pathname);
  }, [wantsNew, canCreateWorkLog, router, pathname]);

  // Fetch work logs
  const { data: workLogs = [], refetch: refetchWorkLogs } = useQuery({
    queryFn: () => getWorkLogs(),
    queryKey: ["workLogs"],
  });

  // Fetch user rates
  const { data: userRates = [] } = useQuery({
    queryFn: () => getUserRates(),
    queryKey: ["userRates"],
  });

  const events = useMemo(
    () => workLogs.map((log: any) => workLogToEvent(log as CalendarLog)),
    [workLogs],
  );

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

  if (!user) return null;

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
          initialView="dayGridMonth"
          views={["dayGridMonth", "timeGridWeek", "timeGridDay", "listWeek"]}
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
