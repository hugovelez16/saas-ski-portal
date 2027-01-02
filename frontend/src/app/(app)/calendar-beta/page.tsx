"use client";
export const dynamic = "force-dynamic";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useConfirm } from "@/components/ui/confirm-dialog";
import { UserCreateWorkLogDialog } from "@/components/work-log/user-dialog";
import { WorkLogDetailSheet } from "@/components/work-log/work-log-detail-sheet";
import { CalendarBeta, type CalendarBetaView } from "@/components/work-log-calendar-beta/calendar-beta";
import { useAuth } from "@/context/AuthContext";
import { useMobileLayout } from "@/hooks/use-mobile-layout";
import { usePermissions } from "@/hooks/use-permissions";
import { getCompany } from "@/lib/api/companies";
import { getWorkLogs } from "@/lib/api/v2/work-log-queries";
import { deleteWorkLog } from "@/lib/api/v2/work-logs";
import { setMobileCreateDate } from "@/lib/mobile-create-date";
import type { WorkLog } from "@/lib/types";
import { cn } from "@/lib/utils";
import { getWorklogTypeLabel } from "@/lib/worklog-definitions";

export default function CalendarBetaPage() {
  const { user } = useAuth();
  const router = useRouter();
  const isMobile = useMobileLayout();
  const { confirm, confirmDialog } = useConfirm();
  const { canCreateWorkLog, hasActiveWorkLogTypes, role, isManaged } = usePermissions();

  const [view, setView] = useState<CalendarBetaView>("month");
  const [selectedDate, setSelectedDate] = useState<Date>(() => new Date());
  const [detailLog, setDetailLog] = useState<WorkLog | null>(null);
  const [isDetailsOpen, setIsDetailsOpen] = useState(false);
  const [editingLog, setEditingLog] = useState<WorkLog | null>(null);
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [initialDate, setInitialDate] = useState<Date | null>(null);
  const [initialStartTime, setInitialStartTime] = useState<string | null>(null);

  const isOtherRole = role === "manager" || role === "platform_admin";

  useEffect(() => {
    if (isOtherRole) router.replace("/calendar");
  }, [isOtherRole, router]);

  useEffect(() => {
    setMobileCreateDate(selectedDate);
    return () => setMobileCreateDate(null);
  }, [selectedDate]);

  const { data: activeCompany = null } = useQuery({
    queryKey: ["company", user?.activeCompanyId],
    queryFn: () => getCompany(user!.activeCompanyId!),
    enabled: Boolean(user?.activeCompanyId),
  });

  const { data: workLogs = [], refetch: refetchWorkLogs } = useQuery({
    queryKey: ["workLogs", user?.activeCompanyId],
    queryFn: () =>
      getWorkLogs(user?.activeCompanyId ? { companyId: user.activeCompanyId } : undefined),
    enabled: Boolean(user?.activeCompanyId),
  });

  if (!user || isOtherRole) return null;
  if (role === null) {
    return <p className="text-sm text-muted-foreground">Cargando calendario...</p>;
  }

  const canCreate = canCreateWorkLog && hasActiveWorkLogTypes;

  const handleCreate = (date: Date, startTime?: string) => {
    // Mediodia local: el dialogo usa toISOString.
    setInitialDate(new Date(date.getFullYear(), date.getMonth(), date.getDate(), 12));
    setInitialStartTime(startTime ?? null);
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

  return (
    <div className={cn("flex flex-col gap-3", !isMobile && "mx-auto w-full max-w-md p-4 md:p-8")}>
      {!isMobile && <h1 className="text-2xl font-semibold text-slate-900">Calendario</h1>}
      {!canCreateWorkLog && role === "worker" && isManaged && (
        <p className="text-xs text-muted-foreground">En esta empresa los turnos los registra el equipo gestor</p>
      )}

      <CalendarBeta
        workLogs={workLogs}
        view={view}
        onViewChange={setView}
        selectedDate={selectedDate}
        onSelectedDateChange={setSelectedDate}
        variant={activeCompany && !isManaged ? "autonomous" : "managed"}
        typeLabelOf={(log) => getWorklogTypeLabel(activeCompany?.worklogDefinitions, log.type)}
        canCreate={canCreate}
        onSelectLog={(log) => {
          setDetailLog(log);
          setIsDetailsOpen(true);
        }}
        onCreate={handleCreate}
      />

      <WorkLogDetailSheet
        log={detailLog}
        open={isDetailsOpen && Boolean(activeCompany)}
        onOpenChange={setIsDetailsOpen}
        company={activeCompany}
        onEdit={(log) => {
          setIsDetailsOpen(false);
          setEditingLog(log);
        }}
        onDelete={handleDeleteLog}
      />

      {canCreate && (
        <UserCreateWorkLogDialog
          open={isCreateOpen}
          onOpenChange={setIsCreateOpen}
          user={user}
          initialDate={initialDate}
          initialStartTime={initialStartTime}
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
