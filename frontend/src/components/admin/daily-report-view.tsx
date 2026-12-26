"use client";

import { useCallback, useMemo, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { Loader2 } from "lucide-react";
import { isForbiddenError } from "@/lib/api";
import { getDailyReport } from "@/lib/api/v2/daily-report";
import { WorkLogCalendar, colorForMember, workLogToEvent } from "@/components/work-log-calendar";
import { CALENDAR_PAGE_KEYS } from "@/lib/calendar-preferences";
import { getWorklogTypeLabel } from "@/lib/worklog-definitions";

interface DailyReportViewProps {
    companyId: string;
}

const VIEWS: Array<"timeGridDay"> = ["timeGridDay"];

/** Parte diario de solo lectura de una empresa, en vista de día. */
export function DailyReportView({ companyId }: DailyReportViewProps) {
    const [dateKey, setDateKey] = useState<string>(format(new Date(), "yyyy-MM-dd"));

    const { data: report, isLoading, isError, error } = useQuery({
        queryKey: ["daily-report", companyId, dateKey],
        queryFn: () => getDailyReport(companyId, dateKey),
        enabled: !!companyId,
        placeholderData: keepPreviousData,
        retry: false,
    });

    const events = useMemo(() => {
        const members = report?.members ?? [];
        const orderedIds = members.map((m) => m.userId);
        return (report?.logs ?? []).map((log) => {
            const member = members.find((m) => m.userId === log.userId);
            const name = [member?.firstName, member?.lastName].filter(Boolean).join(" ") || "Sin nombre";
            const typeLabel = getWorklogTypeLabel(report?.workTypes, log.type);
            return workLogToEvent(
                {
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
                },
                {
                    title: `${name}: ${log.description || typeLabel}`,
                    typeLabel,
                    color: colorForMember(log.userId, orderedIds),
                },
            );
        });
    }, [report]);

    const handleRangeChange = useCallback(({ start }: { start: Date; end: Date }) => {
        setDateKey(format(start, "yyyy-MM-dd"));
    }, []);

    return (
        <div className="space-y-4">
            {isLoading ? (
                <div className="flex justify-center p-4"><Loader2 className="animate-spin" /></div>
            ) : null}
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
                        persistenceKey={CALENDAR_PAGE_KEYS.adminDailyReportView}
                        onRangeChange={handleRangeChange}
                    />
                </div>
            )}
        </div>
    );
}
