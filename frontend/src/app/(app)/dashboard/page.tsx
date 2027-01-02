"use client";
export const dynamic = "force-dynamic";

import { useAuth } from "@/context/AuthContext"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { ChevronLeft, ChevronRight } from "lucide-react"
// Issue #645: esqueleto de carga en lugar de spinner.
import { CardSkeleton } from "@/components/ui/skeletons"
import { useRouter } from "next/navigation"
import { format, subMonths, addMonths, startOfMonth, endOfMonth } from "date-fns"
import { es } from "date-fns/locale"
import api from "@/lib/api"
import { getCompany } from "@/lib/api/companies"
import { getUserRates } from "@/lib/api/settings"
import { hasActiveWorklogTypes } from "@/lib/worklog-definitions"
import { WorkLog } from "@/lib/types"
import { getWorkLogs, getWorkLogSummary } from "@/lib/api/v2/work-log-queries"
import { deleteWorkLog } from "@/lib/api/v2/work-logs"
import { WorkLogDetailsDialog } from "@/components/work-log/details-dialog"
import { WorkLogDetailSheet } from "@/components/work-log/work-log-detail-sheet"
import { UserCreateWorkLogDialog } from "@/components/work-log/user-dialog"
import { useConfirm } from "@/components/ui/confirm-dialog"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useState } from "react"
import { useMobileLayout } from "@/hooks/use-mobile-layout"
import { cn } from "@/lib/utils"

// V3 Components
import { OverviewV3 } from "@/components/dashboard/overview-v2"
import { AnalyticsV2 as AnalyticsV3 } from "@/components/dashboard/analytics-v2"

export default function DashboardPage() {
  const { user, loading } = useAuth()
  const router = useRouter()
  const queryClient = useQueryClient()
  const [activeTab, setActiveTab] = useState("overview")
  const [isDialogOpen, setIsDialogOpen] = useState(false)

  // Dashboard Date State
  const [selectedDate, setSelectedDate] = useState(new Date())
  const handlePrevMonth = () => setSelectedDate(prev => subMonths(prev, 1))
  const handleNextMonth = () => setSelectedDate(prev => addMonths(prev, 1))

  // Edit/Details Dialog State
  const [selectedLog, setSelectedLog] = useState<WorkLog | null>(null)
  const [isEditOpen, setIsEditOpen] = useState(false)
  const [isDetailsOpen, setIsDetailsOpen] = useState(false)
  const [isSheetOpen, setIsSheetOpen] = useState(false)
  const [applyToGroup, setApplyToGroup] = useState(false)
  const isMobile = useMobileLayout()
  const { confirm, confirmDialog } = useConfirm()

  // Queries
  const { data: workLogs = [], isLoading: loadingLogs } = useQuery({
    queryKey: ["workLogs", user?.activeCompanyId],
    queryFn: () => getWorkLogs(),
    enabled: !!user,
  });

  // Issue #339: totales del mes calculados por el servidor (vista movil)
  const monthStartDate = format(startOfMonth(selectedDate), "yyyy-MM-dd");
  const monthEndDate = format(endOfMonth(selectedDate), "yyyy-MM-dd");
  const { data: monthSummary } = useQuery({
    queryKey: ["workLogSummary", user?.activeCompanyId, monthStartDate, monthEndDate],
    queryFn: () =>
      getWorkLogSummary({
        companyId: user?.activeCompanyId ?? undefined,
        startDate: monthStartDate,
        endDate: monthEndDate,
      }),
    enabled: !!user,
  });

  const { data: activeCompany } = useQuery({
    queryKey: ["company", user?.activeCompanyId],
    queryFn: () => getCompany(user!.activeCompanyId!),
    enabled: Boolean(user?.activeCompanyId),
  });
  const activeCompanies = activeCompany ? [activeCompany] : [];

  const { data: userRates = [] } = useQuery({
    queryKey: ["userRates"],
    queryFn: () => getUserRates(),
    enabled: !!user,
  });

  if (loading || !user) {
    return (
      <div className="flex h-full w-full items-center justify-center p-8">
        <CardSkeleton className="w-full max-w-md" />
      </div>
    )
  }

  const handleViewLog = (log: WorkLog) => {
    setSelectedLog(log)
    if (isMobile) {
      setIsSheetOpen(true)
    } else {
      setIsDetailsOpen(true)
    }
  }

  const handleDeleteLog = async (log: WorkLog) => {
    if (!(await confirm({ title: "Eliminar turno", description: "¿Seguro que quieres eliminar este turno?" }))) return
    try {
      await deleteWorkLog(log.id)
      queryClient.invalidateQueries({ queryKey: ["workLogs"] })
      queryClient.invalidateQueries({ queryKey: ["workLogSummary"] })
      setIsSheetOpen(false)
    } catch (error) {
      console.error("Error deleting log", error)
    }
  }

  return (
    <div className={cn("flex-1 space-y-4 pt-6", isMobile ? "px-4 py-0" : "p-8")}>
      <div className="flex items-center justify-between space-y-2">
        <h2 className={cn("font-bold tracking-tight", isMobile ? "text-xl" : "text-3xl")}>Mi panel</h2>
        <div className="flex items-center space-x-2">
          {/* Issue #338: sin tipos de turno activos en la empresa no hay alta */}
          {hasActiveWorklogTypes(activeCompany?.worklogDefinitions) && (
            <UserCreateWorkLogDialog
              user={user}
              onLogUpdate={() => {
                queryClient.invalidateQueries({ queryKey: ["workLogs"] })
                queryClient.invalidateQueries({ queryKey: ["workLogSummary"] })
              }}
            />
          )}
        </div>
      </div>

      <div className="flex items-center justify-between">
        <div className="flex flex-wrap items-center gap-4">
          <h2 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100 capitalize">
            {format(selectedDate, 'MMMM yyyy', { locale: es })}
          </h2>
          <div className="flex items-center gap-1 bg-slate-100 dark:bg-slate-800 rounded-lg p-1">
            <button
              onClick={handlePrevMonth}
              className={cn(
                "hover:bg-white dark:hover:bg-slate-700 rounded-md transition-all shadow-sm",
                isMobile ? "flex h-11 w-11 items-center justify-center" : "p-1"
              )}
              title="Mes anterior"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              onClick={handleNextMonth}
              className={cn(
                "hover:bg-white dark:hover:bg-slate-700 rounded-md transition-all shadow-sm",
                isMobile ? "flex h-11 w-11 items-center justify-center" : "p-1"
              )}
              title="Mes siguiente"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setSelectedDate(new Date())}
              className={cn(
                "text-xs font-medium hover:bg-white dark:hover:bg-slate-700 rounded-md transition-all shadow-sm",
                isMobile ? "h-11 px-3" : "px-2 py-1"
              )}
              title="Volver a hoy"
            >
              Hoy
            </button>
          </div>
        </div>
      </div>

      {isMobile ? (
        <OverviewV3
          workLogs={workLogs}
          companies={activeCompanies}
          activeCompanyId={user?.activeCompanyId}
          onAddRecord={() => { }}
          onNavigate={setActiveTab}
          selectedDate={selectedDate}
          onViewLog={handleViewLog}
          summary={monthSummary}
        />
      ) : (
      <Tabs defaultValue="overview" value={activeTab} onValueChange={setActiveTab} className="space-y-4">
        <TabsList className="bg-slate-100 p-1 rounded-lg">
          <TabsTrigger value="overview" className="data-[state=active]:bg-white data-[state=active]:shadow-sm">Vista General</TabsTrigger>
          <TabsTrigger value="analytics" className="data-[state=active]:bg-white data-[state=active]:shadow-sm">Analítica</TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="space-y-4 animate-in fade-in-50 duration-300">
          <OverviewV3
            workLogs={workLogs}
            companies={activeCompanies}
            activeCompanyId={user?.activeCompanyId}
            onAddRecord={() => { }}
            onNavigate={setActiveTab}
            selectedDate={selectedDate}
            onViewLog={handleViewLog}
            summary={monthSummary}
          />
        </TabsContent>

        <TabsContent value="analytics" className="space-y-4 animate-in fade-in-50 duration-300">
          <AnalyticsV3
            workLogs={workLogs}
            selectedDate={selectedDate}
            companies={activeCompanies}
            activeCompanyId={user?.activeCompanyId}
          />
        </TabsContent>

      </Tabs>
      )}

      {/* Edit Log Dialog: sin tipos activos solo se monta al editar (issue #338) */}
      {(hasActiveWorklogTypes(activeCompany?.worklogDefinitions) || isEditOpen) && (
        <UserCreateWorkLogDialog
          user={user}
          open={isEditOpen}
          onOpenChange={setIsEditOpen}
          logToEdit={selectedLog}
          applyToGroup={applyToGroup}
          onLogUpdate={() => {
            queryClient.invalidateQueries({ queryKey: ["workLogs"] })
            queryClient.invalidateQueries({ queryKey: ["workLogSummary"] })
            setIsEditOpen(false)
          }}
        >
          <div className="hidden" />
        </UserCreateWorkLogDialog>
      )}
      
      {/* Details Dialog */}
      <WorkLogDetailsDialog
        log={selectedLog}
        open={isDetailsOpen}
        onOpenChange={setIsDetailsOpen}
        companies={activeCompanies}
        userSettings={
          selectedLog
            ? userRates.find(r => r.companyId === selectedLog.companyId) || null
            : null
        }
        onEdit={(log, group) => {
          setApplyToGroup(group)
          setIsDetailsOpen(false)
          setIsEditOpen(true)
        }}
      />

      {/* Mobile Detail Sheet */}
      <WorkLogDetailSheet
        log={selectedLog}
        open={isSheetOpen}
        onOpenChange={setIsSheetOpen}
        company={activeCompany ?? null}
        onEdit={() => {
          setApplyToGroup(false)
          setIsSheetOpen(false)
          setIsEditOpen(true)
        }}
        onDelete={handleDeleteLog}
      />
      {confirmDialog}
    </div>
  )
}
