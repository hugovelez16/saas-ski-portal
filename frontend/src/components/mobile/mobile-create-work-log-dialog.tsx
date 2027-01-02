"use client";

import { useCallback, useMemo } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { getCompaniesDetailed, getCompany } from "@/lib/api/companies";
import { ManagerAddWorkLogDialog } from "@/components/work-log/manager-add-log-dialog";
import { UserCreateWorkLogDialog } from "@/components/work-log/user-dialog";
import { notifyWorkLogsChanged } from "@/lib/work-log-events";

interface MobileCreateWorkLogDialogProps {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    activeRole: "worker" | "manager";
    user: {
        id: string;
        firstName?: string | null;
        lastName?: string | null;
        activeCompanyId?: string | null;
    };
    /** Solo alta del trabajador (#822). */
    initialDate?: Date | null;
    initialStartTime?: string | null;
}

/**
 * Dialogo de alta de turno montado en el shell movil para abrirse desde el "+"
 * sin navegar fuera de la pantalla actual (#360).
 */
export function MobileCreateWorkLogDialog({
    open,
    onOpenChange,
    activeRole,
    user,
    initialDate,
    initialStartTime,
}: MobileCreateWorkLogDialogProps) {
    const queryClient = useQueryClient();
    const activeCompanyId = user.activeCompanyId ?? null;
    const isManager = activeRole === "manager";

    const { data: companiesDetailed = [] } = useQuery({
        queryKey: ["companiesDetailed"],
        queryFn: () => getCompaniesDetailed(),
        enabled: open && isManager && Boolean(activeCompanyId),
    });

    const { data: activeCompany } = useQuery({
        queryKey: ["company", activeCompanyId],
        queryFn: () => getCompany(activeCompanyId as string),
        enabled: open && isManager && Boolean(activeCompanyId),
    });

    const selectedCompany = useMemo(
        () => companiesDetailed.find((company) => company.id === activeCompanyId) ?? null,
        [companiesDetailed, activeCompanyId],
    );

    const companyMembers = useMemo(() => {
        if (!selectedCompany?.members) return [];
        return selectedCompany.members.map((member) => ({
            ...member.user,
            id: member.user?.id ?? member.userId,
            relationRole: member.role,
            relationIsActive: member.isActive,
        }));
    }, [selectedCompany]);

    const handleWorkLogCreated = useCallback(() => {
        void queryClient.invalidateQueries({ queryKey: ["workLogs"] });
        void queryClient.invalidateQueries({ queryKey: ["workLogSummary"] });
        void queryClient.invalidateQueries({ queryKey: ["workLogsToday"] });
        void queryClient.invalidateQueries({ queryKey: ["companyDashboardSummary"] });
        void queryClient.invalidateQueries({ queryKey: ["companyWorkLogs"] });
        void queryClient.invalidateQueries({ queryKey: ["companyBillingSummary"] });
        void queryClient.invalidateQueries({ queryKey: ["daily-report"] });
        void queryClient.invalidateQueries({ queryKey: ["work-logs-daily-manager"] });
        notifyWorkLogsChanged();
    }, [queryClient]);

    if (isManager) {
        if (!activeCompanyId) return null;
        return (
            <ManagerAddWorkLogDialog
                open={open}
                onOpenChange={onOpenChange}
                companyId={activeCompanyId}
                companyName={selectedCompany?.name || activeCompany?.name || "Empresa"}
                worklogDefinitions={selectedCompany?.worklogDefinitions || activeCompany?.worklogDefinitions}
                users={companyMembers}
                onSuccess={handleWorkLogCreated}
            >
                <span className="hidden" />
            </ManagerAddWorkLogDialog>
        );
    }

    return (
        <UserCreateWorkLogDialog
            open={open}
            onOpenChange={onOpenChange}
            user={user}
            initialDate={initialDate}
            initialStartTime={initialStartTime}
            onLogUpdate={handleWorkLogCreated}
        >
            <span className="hidden" />
        </UserCreateWorkLogDialog>
    );
}
