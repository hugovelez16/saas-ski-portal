"use client";
export const dynamic = "force-dynamic";

// Parte diario del worker (R-ACC-62, R-ACC-78, R-TUR-31, R-TUR-32): vista de dia de solo lectura,
// sin detalle ni alta de turnos y sin importes. El backend decide el acceso; aqui solo se oculta.
import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { toast } from "@/hooks/use-toast";
import { Building2, CalendarDays } from "lucide-react";
// Issue #645: esqueleto de tarjeta durante la carga.
import { CardSkeleton } from "@/components/ui/skeletons";
import {
  type CalendarLog,
  WorkLogCalendar,
  colorForMember,
  stripAmounts,
  workLogToEvent,
} from "@/components/work-log-calendar";
import { isPlatformAdminUser, useAuth } from "@/context/AuthContext";
import { getDailyReport } from "@/lib/api/v2/daily-report";
import { NO_ACCESS_MESSAGE, isForbiddenError } from "@/lib/api";
import { CALENDAR_PAGE_KEYS } from "@/lib/calendar-preferences";
import { getWorklogTypeLabel } from "@/lib/worklog-definitions";

const MODULE_INACTIVE_MESSAGE = "El módulo Parte diario no está activo para tu empresa";

export default function DailyReportPage() {
  const { user } = useAuth();
  const router = useRouter();
  const redirected = useRef(false);
  const companyId = user?.activeCompanyId ?? null;
  // Un 403 para un worker es falta de permiso (el guard lo redirige); para el admin de plataforma
  // es el modulo apagado en la empresa, y se le muestra el aviso para que lo diagnostique.
  const isPlatformAdmin = isPlatformAdminUser(user);
  const [dateKey, setDateKey] = useState(() => format(new Date(), "yyyy-MM-dd"));

  const handleRangeChange = useCallback(({ start }: { start: Date; end: Date }) => {
    setDateKey(format(start, "yyyy-MM-dd"));
  }, []);

  const {
    data: dailyReport,
    isLoading,
    isError,
    error,
  } = useQuery({
    queryKey: ["daily-report", companyId, dateKey],
    queryFn: () => getDailyReport(companyId as string, dateKey),
    enabled: Boolean(companyId),
    retry: false,
  });

  const events = useMemo(() => {
    if (!dailyReport) return [];
    const members = [...dailyReport.members].sort((a, b) => a.sortOrder - b.sortOrder);
    const orderedIds = members.map((m) => m.userId);
    const names = new Map(
      members.map((m) => [m.userId, `${m.firstName ?? ""} ${m.lastName ?? ""}`.trim() || "Sin nombre"]),
    );
    return dailyReport.logs.map((log) => {
      const safeLog: CalendarLog = {
        ...stripAmounts(log),
        date: null,
        notes: null,
      };
      const typeLabel = getWorklogTypeLabel(dailyReport.workTypes, log.type);
      return workLogToEvent(safeLog, {
        title: `${names.get(log.userId) ?? "Desconocido"}: ${log.description || typeLabel}`,
        typeLabel,
        color: colorForMember(log.userId, orderedIds),
      });
    });
  }, [dailyReport]);

  // Issue #307: el 403 de un worker redirige con aviso; el PA no se redirige.
  const redirectForbidden = isError && isForbiddenError(error) && !isPlatformAdmin;

  useEffect(() => {
    if (!redirectForbidden || redirected.current) return;
    redirected.current = true;
    toast({ title: NO_ACCESS_MESSAGE });
    router.replace("/dashboard");
  }, [redirectForbidden, router]);

  if (!user) return null;

  const header = (
    <h1 className="flex items-center gap-2 text-lg font-semibold md:text-2xl">
      <CalendarDays className="h-6 w-6 text-indigo-600" />
      Parte Diario
    </h1>
  );

  if (!companyId) {
    return (
      <div className="flex flex-1 flex-col gap-4 p-4 md:p-8">
        {header}
        <div className="flex flex-col items-center justify-center p-8 text-center text-muted-foreground">
          <Building2 className="mb-4 h-12 w-12 opacity-20" />
          <p className="text-lg font-semibold">Sin empresa seleccionada</p>
          <p className="text-sm">Selecciona una empresa para consultar el parte diario.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-1 flex-col gap-4 p-4 md:gap-8 md:p-8">
      {header}
      {redirectForbidden ? null : isError ? (
        <p role="alert" className="text-sm text-destructive">
          {isForbiddenError(error)
            ? MODULE_INACTIVE_MESSAGE
            : "No se pudo cargar el parte diario. Inténtalo de nuevo más tarde."}
        </p>
      ) : (
        <>
          {/* Issue #645: esqueleto de tarjeta mientras carga el parte diario. */}
          {isLoading && <CardSkeleton className="mb-4" />}
          <div className="min-w-0 overflow-x-auto rounded-xl border bg-white p-4 shadow-sm dark:bg-slate-950">
            <WorkLogCalendar
              events={events}
              initialView="timeGridDay"
              views={["timeGridDay"]}
              persistenceKey={CALENDAR_PAGE_KEYS.dailyReport}
              onRangeChange={handleRangeChange}
            />
          </div>
        </>
      )}
    </div>
  );
}
