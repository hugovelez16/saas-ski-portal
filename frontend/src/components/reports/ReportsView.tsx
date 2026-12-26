"use client";

import { useState, useMemo } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { format, startOfMonth, endOfMonth, setMonth, setYear } from "date-fns";
import { es } from "date-fns/locale";
import { mkConfig, generateCsv, download } from "export-to-csv";
import { Loader2, AlertCircle, FileText, Download, CalendarIcon, FileSpreadsheet, Building2, User as UserIcon, Copy } from "lucide-react";
import { DateRange } from "react-day-picker";
import { useRouter } from "next/navigation";
import { useToast } from "@/hooks/use-toast";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Card, CardContent, CardDescription, CardHeader, CardTitle, CardFooter } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { useAuth } from "@/context/AuthContext";
import { getCompany, getCompanyMembers, getCompaniesDetailed } from "@/lib/api/companies";
import { getAllWorkLogReport, getAllWorkLogs, getWorkLogReport, getWorkLogSummary } from "@/lib/api/v2/work-log-queries";
import { useModules } from "@/hooks/useModules";
import { Company } from "@/lib/types";
import { getWorklogTypeLabel } from "@/lib/worklog-definitions";
import { sanitizeCsvText, toDecimalComma } from "@/lib/csv";

/**
 * "personal": informe propio (/reports), sin modulo. "company": informe de la empresa
 * o de un empleado (/manager/reports), con el modulo reports.
 */
export function ReportsView({ scope }: { scope: "personal" | "company" }) {
    const { user } = useAuth();
    const router = useRouter();
    const { toast } = useToast();
    const queryClient = useQueryClient();

    const isCompanyScope = scope === "company";
    const isAdmin = Boolean(user?.role === 'admin' || user?.isPlatformAdmin);
    const { hasModule, isLoading: loadingModules } = useModules(isCompanyScope ? user?.activeCompanyId ?? undefined : undefined);
    // La plataforma admin queda exenta del modulo
    const canUseScope = !isCompanyScope || isAdmin || hasModule("reports");
    const listsAllCompanies = isCompanyScope && isAdmin;

    // -- Queries --
    const companiesQuery = {
        queryFn: async (): Promise<Company[]> => {
            if (listsAllCompanies) return getCompaniesDetailed({ asAdmin: true });
            if (!user?.activeCompanyId) return [];
            return [await getCompany(user.activeCompanyId)];
        },
        queryKey: listsAllCompanies ? ['allCompanies'] : ['reportCompanies', user?.activeCompanyId],
    };
    const { data: companies = [], isSuccess: companiesLoaded } = useQuery({
        ...companiesQuery,
        enabled: !!user && canUseScope
    });

    // Prioridad: eleccion > empresa activa (token) > primera disponible
    const [chosenCompanyId, setSelectedCompanyId] = useState<string>("");
    const selectedCompanyId = chosenCompanyId || user?.activeCompanyId || companies[0]?.id || "";

    const { data: members = [] } = useQuery({
        queryFn: () => getCompanyMembers(selectedCompanyId),
        queryKey: ['reportUsers', selectedCompanyId],
        enabled: isCompanyScope && !!selectedCompanyId && canUseScope
    });

    // Normalize users list for the selector
    const userOptions = useMemo(() => (members as any[]).map((m: any) => ({
        id: m.userId as string,
        name: m.user ? `${m.user.firstName} ${m.user.lastName}` : 'Unknown',
        role: m.role
    })), [members]);

    // -- State --
    const [chosenReportType, setReportType] = useState<"individual" | "company">("company");
    const reportType = isCompanyScope ? chosenReportType : "individual";
    const [chosenUserId, setSelectedUserId] = useState<string>("");
    // Empleado del informe: el propio en "personal"; en "company", el elegido o el primer miembro
    const selectedUserId = !isCompanyScope
        ? user?.id ?? ""
        : userOptions.some(o => o.id === chosenUserId) ? chosenUserId : userOptions[0]?.id ?? "";
    const ownName = `${user?.firstName} ${user?.lastName}`;

    const [mode, setMode] = useState<"month" | "season" | "custom">("month");
    const [error, setError] = useState<string | null>(null);
    const [loading, setLoading] = useState<string | null>(null);

    // Month Mode State
    const currentYear = new Date().getFullYear();
    const [selectedMonth, setSelectedMonth] = useState<string>(new Date().getMonth().toString());
    const [selectedYear, setSelectedYear] = useState<string>(currentYear.toString());

    // Season Mode State
    const getInitialSeason = () => {
        const now = new Date();
        const month = now.getMonth();
        const year = now.getFullYear();
        if (month >= 6) return `${year}/${year + 1}`;
        return `${year - 1}/${year}`;
    };
    const [selectedSeason, setSelectedSeason] = useState<string>(getInitialSeason());

    // Custom Mode State
    const [dateRange, setDateRange] = useState<DateRange | undefined>({
        from: new Date(),
        to: new Date()
    });

    // Text Summary State
    const [textDialogOpen, setTextDialogOpen] = useState(false);
    const [generatedText, setGeneratedText] = useState("");

    if (user && isCompanyScope && loadingModules) {
        return (
            <div className="container mx-auto py-8 max-w-3xl px-4 flex justify-center">
                <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
            </div>
        );
    }

    // Fallback UI if no accessible companies
    if (user && isCompanyScope && (!canUseScope || (companiesLoaded && companies.length === 0))) {
        return (
            <div className="container mx-auto py-8 max-w-3xl px-4 text-center">
                <h1 className="text-3xl font-bold mb-8">Informes</h1>
                <Card className="p-12">
                    <div className="flex flex-col items-center gap-4">
                        <AlertCircle className="h-12 w-12 text-muted-foreground" />
                        <CardTitle>Módulo de informes no habilitado</CardTitle>
                        <CardDescription>
                            No tienes acceso al módulo de informes en ninguna de tus empresas actuales. 
                            Contacta con tu administrador para solicitar acceso.
                        </CardDescription>
                        <Button variant="outline" onClick={() => router.push('/dashboard')}>
                            Volver al Dashboard
                        </Button>
                    </div>
                </Card>
            </div>
        );
    }



    const generateSeasons = () => {
        const seasons = [];
        for (let i = -4; i <= 1; i++) {
            const start = currentYear + i;
            seasons.push(`${start}/${start + 1}`);
        }
        return seasons;
    };

    const getSeasonRange = (seasonStr: string) => {
        const [startYearStr, endYearStr] = seasonStr.split('/');
        const startYear = parseInt(startYearStr);
        const endYear = parseInt(endYearStr);
        const start = new Date(startYear, 10, 1); // Nov 1
        const end = new Date(endYear, 4, 31); // May 31
        return { start, end };
    };

    // Espera a la empresa si aun se esta cargando al pulsar un boton
    const loadCompanies = () => queryClient.ensureQueryData(companiesQuery);

    const getDateRangeAndTitle = (companyList: Company[] = companies) => {
        let start: Date;
        let end: Date;
        let title = "";
        let filename = "";

        // Determine context prefix
        let prefix = "Report";
        if (reportType === "company") {
            const cName = companyList.find(c => c.id === selectedCompanyId)?.name || 'Company';
            prefix = `CompanyReport_${cName.replace(/\s+/g, '')}`;
        } else if (isCompanyScope) {
            const u = userOptions.find(m => m.id === selectedUserId);
            if (u) prefix = `Report_${u.name.replace(/\s+/g, '')}`;
        }

        if (mode === "month") {
            start = startOfMonth(setMonth(setYear(new Date(), parseInt(selectedYear)), parseInt(selectedMonth)));
            end = endOfMonth(start);
            title = `Reporte ${format(start, 'MMMM yyyy', { locale: es })}`;
            filename = `${prefix}_${format(start, 'MMMM_yyyy', { locale: es })}`;
        } else if (mode === "season") {
            const range = getSeasonRange(selectedSeason);
            start = range.start;
            end = range.end;
            title = `Reporte Temporada ${selectedSeason}`;
            filename = `${prefix}_Season_${selectedSeason.replace('/', '-')}`;
        } else {
            if (!dateRange?.from || !dateRange?.to) {
                return null;
            }
            start = dateRange.from;
            end = dateRange.to;
            title = "Reporte Personalizado";
            filename = `${prefix}_Custom_${format(start, 'yyyyMMdd')}_${format(end, 'yyyyMMdd')}`;
        }
        return { start, end, title, filename };
    };

    // Filtros compartidos por las filas de detalle y el resumen
    const buildParams = (start: Date, end: Date) => ({
        companyId: selectedCompanyId || undefined,
        ...(reportType === 'individual' ? { userId: selectedUserId } : {}),
        startDate: format(start, 'yyyy-MM-dd'),
        endDate: format(end, 'yyyy-MM-dd'),
    });

    // Resumen y opcionalmente filas. El informe propio es gratis y no usa /work-logs/reports (exige modulo)
    const fetchReportData = async (start: Date, end: Date, includeLogs: boolean) => {
        const params = buildParams(start, end);
        if (!isCompanyScope) {
            const [items, summary] = await Promise.all([
                includeLogs ? getAllWorkLogs(params) : [],
                getWorkLogSummary(params),
            ]);
            return { items, summary };
        }
        if (!includeLogs) {
            return getWorkLogReport({ ...params, includeLogs });
        }
        return getAllWorkLogReport({ ...params, includeLogs });
    };

    const fetchRows = async (start: Date, end: Date) => {
        if (!isCompanyScope) return getAllWorkLogs(buildParams(start, end));
        return (await fetchReportData(start, end, true)).items;
    };

    const validateEmployee = () => {
        if (reportType === 'individual' && !selectedUserId) {
            setError("Selecciona un empleado.");
            return false;
        }
        return true;
    };

    const handleNativePDF = async () => {
        setError(null);
        const range = getDateRangeAndTitle();
        if (!range) {
            setError("Rango de fechas inválido.");
            return;
        }
        if (!validateEmployee()) return;

        setLoading('native');

        try {
            const { pdf } = await import("@react-pdf/renderer");
            const companyList = await loadCompanies();
            const { filename } = getDateRangeAndTitle(companyList) ?? range;

            // Totales y desgloses: siempre del resumen. Filas de detalle solo para el informe individual.
            const reportData = await fetchReportData(range.start, range.end, reportType !== 'company');
            const summary = reportData.summary;
            const logs = reportData.items;
            const hasRows = summary.totals.logsCount > 0;
            if (!hasRows) {
                setError("No hay registros dentro del rango seleccionado.");
                setLoading(null);
                return;
            }

            let blob: Blob;

            if (reportType === 'company') {
                const { CompanyPDFReport } = await import("@/components/reports/CompanyPDFReport");

                const company = companyList.find(c => c.id === selectedCompanyId) || {
                    id: '0', 
                    name: 'Company', 
                    settings: {},
                    taxConfig: {},
                    worklogDefinitions: {}
                } as any;

                const employeeStats = summary.byUser.map(stat => {
                    const u = userOptions.find(o => o.id === stat.userId);
                    return {
                        userId: stat.userId,
                        name: u ? u.name : `User ${stat.userId}`,
                        totalHours: stat.hours,
                        totalAmount: stat.net,
                        totalGross: stat.gross,
                        totalNet: stat.net,
                        totalDays: stat.uniqueDays
                    };
                });

                blob = await pdf(
                    <CompanyPDFReport
                        company={company}
                        employeeStats={employeeStats}
                        title={range.title}
                        startDate={range.start}
                        endDate={range.end}
                    />
                ).toBlob();

            } else {
                // Individual Report
                const { PDFReport } = await import("@/components/reports/PDFReport");

                logs.sort((a, b) => {
                    const dateA = a.date || a.startDate || a.createdAt;
                    const dateB = b.date || b.startDate || b.createdAt;
                    return new Date(dateA as string).getTime() - new Date(dateB as string).getTime();
                });

                blob = await pdf(
                    <PDFReport
                        workLogs={logs}
                        summary={summary}
                        worklogDefinitions={companyList.find(c => c.id === selectedCompanyId)?.worklogDefinitions}
                        title={range.title}
                        dateRange={{ from: range.start, to: range.end }}
                    />
                ).toBlob();
            }

            const url = URL.createObjectURL(blob);
            const link = document.createElement('a');
            link.href = url;
            link.download = `${filename}.pdf`;
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);

        } catch (e) {
            console.error(e);
            setError("Error al generar el PDF.");
        } finally {
            setLoading(null);
        }
    }

    const handleGenerateText = async () => {
        setError(null);
        const range = getDateRangeAndTitle();
        if (!range) { setError("Rango de fechas inválido."); return; }
        if (!validateEmployee()) return;
        setLoading('text');

        try {
            const companyList = await loadCompanies();
            const reportData = await fetchReportData(range.start, range.end, true);
            const logs = reportData.items;
            if (!logs || logs.length === 0) {
                setError(`No hay registros. (Empresa: ${selectedCompanyId || 'N/A'}, Usuario: ${selectedUserId}, Fechas: ${format(range.start, 'yyyy-MM-dd')} al ${format(range.end, 'yyyy-MM-dd')})`);
                setLoading(null);
                return;
            }

            // Generar el texto utilizando el sistema modular
            const company = companyList.find(c => c.id === selectedCompanyId);

            const { generateTextReport } = await import("@/lib/reports/textGenerators");
            
            const summary = reportData.summary;

            const fullText = generateTextReport(logs, {
                company,
                companyId: selectedCompanyId,
                userId: selectedUserId,
                startDate: range.start,
                endDate: range.end,
                summary,
                worklogDefinitions: company?.worklogDefinitions
            });

            setGeneratedText(fullText);
            setTextDialogOpen(true);

        } catch (e) {
            console.error(e);
            setError("Error al generar el texto.");
        } finally {
            setLoading(null);
        }
    };

    const handleCopyText = async () => {
        try {
            await navigator.clipboard.writeText(generatedText);
            toast({ title: "Copiado", description: "Resumen copiado al portapapeles." });
            setTextDialogOpen(false);
        } catch (e) {
            toast({ variant: "destructive", title: "Error", description: "No se pudo copiar automáticamente. Intenta seleccionarlo manualmente." });
        }
    };

    // ... CSV Handler (simplified) ...
    const handleGenerateCSV = async () => {
        setError(null);
        const range = getDateRangeAndTitle();
        if (!range) { setError("Rango de fechas inválido."); return; }
        if (!validateEmployee()) return;
        setLoading('csv');

        try {
            const companyList = await loadCompanies();
            const { filename } = getDateRangeAndTitle(companyList) ?? range;
            const logs = await fetchRows(range.start, range.end);
            if (!logs || logs.length === 0) {
                setError("No hay registros.");
                setLoading(null);
                return;
            }
            const csvConfig = mkConfig({ fieldSeparator: ';', useKeysAsHeaders: true, filename });
            const data = logs.map(log => {
                const company = companyList.find(c => c.id === log.companyId);
                return {
                    Fecha: sanitizeCsvText(log.date || log.startDate || ''),
                    Tipo: sanitizeCsvText(getWorklogTypeLabel(company?.worklogDefinitions, log.type)),
                    Empresa: sanitizeCsvText(company?.name || log.companyId || 'N/A'),
                    Usuario: sanitizeCsvText(isCompanyScope ? userOptions.find(u => u.id === log.userId)?.name || log.userId : ownName),
                    Importe: toDecimalComma(Number(log.netAmount ?? log.grossAmount ?? log.amount ?? 0))
                };
            });
            const csv = generateCsv(csvConfig)(data);
            download(csvConfig)(csv);
        } catch (e) {
            console.error(e);
            setError("Error al generar el CSV.");
        } finally {
            setLoading(null);
        }
    };


    return (
        <div className="container mx-auto py-8 max-w-3xl px-4">
            <h1 className="text-2xl font-bold mb-8 sm:text-3xl">{isCompanyScope ? "Informes y Exportación" : "Mis informes"}</h1>

            {isCompanyScope && (
            <Card className="mb-8">
                <CardHeader>
                    <CardTitle>Configuración de Reporte</CardTitle>
                    <CardDescription>Define el alcance y filtros del reporte</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                    {/* Filters Section */}
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        {/* Company Selector */}
                        {companies.length > 0 && (
                            <div className="space-y-2">
                                <Label>Empresa</Label>
                                <Select value={selectedCompanyId} onValueChange={setSelectedCompanyId} disabled={!!user?.activeCompanyId}>
                                    <SelectTrigger><SelectValue placeholder="Seleccionar empresa" /></SelectTrigger>
                                    <SelectContent>
                                        {companies.map(c => (
                                            <SelectItem key={c.id} value={c.id}><span data-sensitive>{c.name}</span></SelectItem>
                                        ))}
                                    </SelectContent>
                                </Select>
                            </div>
                        )}

                        {/* Report Type */}
                        <div className="space-y-2">
                            <Label>Tipo de Informe</Label>
                            <div className="flex items-center gap-2 bg-slate-100 dark:bg-slate-900 p-1 rounded-md">
                                <Button
                                    variant={reportType === 'company' ? 'default' : 'ghost'}
                                    size="sm"
                                    onClick={() => setReportType('company')}
                                    className="min-h-11 flex-1"
                                >
                                    <Building2 size={14} className="mr-2" /> Empresa
                                </Button>
                                <Button
                                    variant={reportType === 'individual' ? 'default' : 'ghost'}
                                    size="sm"
                                    onClick={() => setReportType('individual')}
                                    className="min-h-11 flex-1"
                                >
                                    <UserIcon size={14} className="mr-2" /> Individual
                                </Button>
                            </div>
                        </div>
                    </div>

                    {/* User Selector (Only if Individual) */}
                    {reportType === 'individual' && (
                        <div className="space-y-2">
                            <Label>Empleado</Label>
                            <Select value={selectedUserId} onValueChange={setSelectedUserId}>
                                <SelectTrigger><SelectValue /></SelectTrigger>
                                <SelectContent>
                                    {userOptions.map(m => (
                                        <SelectItem key={m.id} value={m.id}>
                                            <span data-sensitive>{m.name}</span> ({m.role || 'Usuario'})
                                        </SelectItem>
                                    ))}
                                </SelectContent>
                            </Select>
                        </div>
                    )}
                </CardContent>
            </Card>
            )}

            <Card>
                <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                        <FileText className="h-6 w-6" />
                        Generar Documento
                    </CardTitle>
                    <CardDescription>
                        Selecciona el periodo deseado.
                    </CardDescription>
                </CardHeader>
                <CardContent className="space-y-6">
                    <RadioGroup defaultValue="month" value={mode} onValueChange={(v) => { setMode(v as any); setError(null); }} className="grid grid-cols-1 md:grid-cols-3 gap-4">
                        {/* Existing Radio Group Items (Month, Season, Custom) - Keeping same structure */}
                        <div>
                            <RadioGroupItem value="month" id="month" className="peer sr-only" />
                            <Label htmlFor="month" className="flex flex-col items-center justify-between rounded-md border-2 border-muted bg-popover p-4 hover:bg-accent hover:text-accent-foreground peer-data-[state=checked]:border-primary [&:has([data-state=checked])]:border-primary cursor-pointer text-center h-full">
                                <span className="mb-2 text-lg font-semibold">Mes</span>
                                <span className="text-sm text-muted-foreground">Mensual</span>
                            </Label>
                        </div>
                        <div>
                            <RadioGroupItem value="season" id="season" className="peer sr-only" />
                            <Label htmlFor="season" className="flex flex-col items-center justify-between rounded-md border-2 border-muted bg-popover p-4 hover:bg-accent hover:text-accent-foreground peer-data-[state=checked]:border-primary [&:has([data-state=checked])]:border-primary cursor-pointer text-center h-full">
                                <span className="mb-2 text-lg font-semibold">Temporada</span>
                                <span className="text-sm text-muted-foreground">Nov - May</span>
                            </Label>
                        </div>
                        <div>
                            <RadioGroupItem value="custom" id="custom" className="peer sr-only" />
                            <Label htmlFor="custom" className="flex flex-col items-center justify-between rounded-md border-2 border-muted bg-popover p-4 hover:bg-accent hover:text-accent-foreground peer-data-[state=checked]:border-primary [&:has([data-state=checked])]:border-primary cursor-pointer text-center h-full">
                                <span className="mb-2 text-lg font-semibold">Custom</span>
                                <span className="text-sm text-muted-foreground">Rango</span>
                            </Label>
                        </div>
                    </RadioGroup>

                    <div className="p-4 border rounded-lg bg-slate-50 dark:bg-slate-900/50 min-h-[120px] flex items-center justify-center">
                        {mode === "month" && (
                            <div className="flex flex-col gap-6 w-full max-w-sm mx-auto">
                                <div className="space-y-2">
                                    <Label className="text-center block">Año</Label>
                                    <Select value={selectedYear} onValueChange={setSelectedYear}>
                                        <SelectTrigger className="w-full text-center font-medium"><SelectValue /></SelectTrigger>
                                        <SelectContent>
                                            {Array.from({ length: 5 }).map((_, i) => (
                                                <SelectItem key={i} value={(currentYear - 2 + i).toString()}>
                                                    {currentYear - 2 + i}
                                                </SelectItem>
                                            ))}
                                        </SelectContent>
                                    </Select>
                                </div>

                                <div className="space-y-2">
                                    <Label className="text-center block">Mes</Label>
                                    <div className="grid grid-cols-3 gap-2">
                                        {Array.from({ length: 12 }).map((_, i) => {
                                            const isSelected = i.toString() === selectedMonth;
                                            return (
                                                <Button
                                                    key={i}
                                                    variant={isSelected ? "default" : "outline"}
                                                    onClick={() => setSelectedMonth(i.toString())}
                                                    className={cn("h-11 text-xs capitalize sm:h-9", isSelected ? "" : "hover:bg-accent")}
                                                >
                                                    {format(new Date(2000, i, 1), 'MMM', { locale: es })}
                                                </Button>
                                            )
                                        })}
                                    </div>
                                </div>
                            </div>
                        )}

                        {mode === "season" && (
                            <div className="space-y-2 w-full">
                                <Label>Seleccionar Temporada</Label>
                                <Select value={selectedSeason} onValueChange={setSelectedSeason}>
                                    <SelectTrigger><SelectValue /></SelectTrigger>
                                    <SelectContent>
                                        {generateSeasons().map((s) => (
                                            <SelectItem key={s} value={s}>Temporada {s}</SelectItem>
                                        ))}
                                    </SelectContent>
                                </Select>
                            </div>
                        )}

                        {mode === "custom" && (
                            <div className="space-y-2 w-full flex flex-col items-center">
                                <Label className="mb-2">Rango de Fechas</Label>
                                <Popover>
                                    <PopoverTrigger asChild>
                                        <Button id="date" variant={"outline"} className={cn("min-h-11 w-full justify-start text-left font-normal sm:w-[300px]", !dateRange && "text-muted-foreground")}>
                                            <CalendarIcon className="mr-2 h-4 w-4" />
                                            {dateRange?.from ? (
                                                dateRange.to ? <>{format(dateRange.from, "LLL dd, y", { locale: es })} - {format(dateRange.to, "LLL dd, y", { locale: es })}</> : format(dateRange.from, "LLL dd, y", { locale: es })
                                            ) : <span>Selecciona fechas</span>}
                                        </Button>
                                    </PopoverTrigger>
                                    <PopoverContent className="w-auto max-w-[calc(100vw-2rem)] overflow-auto p-0" align="center">
                                        <Calendar initialFocus mode="range" defaultMonth={dateRange?.from} selected={dateRange} onSelect={setDateRange} numberOfMonths={2} locale={es} />
                                    </PopoverContent>
                                </Popover>
                            </div>
                        )}
                    </div>

                    {error && (
                        <div className="flex items-center gap-2 p-3 text-sm text-red-600 bg-red-50 dark:bg-red-900/20 rounded-md border border-red-100 dark:border-red-900/50">
                            <AlertCircle size={16} />
                            <span data-sensitive>{error}</span>
                        </div>
                    )}
                </CardContent>
                <CardFooter className="flex-col gap-3">
                    {/* Visual Button - Disabled for Company Mode */}


                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full">
                        <Button onClick={handleNativePDF} disabled={loading === 'native'} variant="outline" className="w-full min-h-11 h-auto py-3 whitespace-normal">
                            {loading === 'native' ? <Loader2 className="mr-2 h-4 w-4 animate-spin shrink-0" /> : <Download className="mr-2 h-4 w-4 shrink-0" />}
                            <span className="truncate">Descargar PDF ({reportType === 'company' ? 'Empresa' : 'Individual'})</span>
                        </Button>

                        <Button onClick={handleGenerateText} disabled={loading === 'text'} variant="outline" className="w-full min-h-11 h-auto py-3 whitespace-normal">
                            {loading === 'text' ? <Loader2 className="mr-2 h-4 w-4 animate-spin shrink-0" /> : <Copy className="mr-2 h-4 w-4 shrink-0" />}
                            <span className="truncate">Copiar Resumen</span>
                        </Button>

                        {/* CSV - Simplified basic export */}
                        <Button onClick={handleGenerateCSV} disabled={loading === 'csv'} variant="outline" className="w-full min-h-11 h-auto py-3 whitespace-normal sm:col-span-2">
                            {loading === 'csv' ? <Loader2 className="mr-2 h-4 w-4 animate-spin shrink-0" /> : <FileSpreadsheet className="mr-2 h-4 w-4 shrink-0" />}
                            Descargar CSV
                        </Button>
                    </div>
                </CardFooter>
            </Card>

            {/* Text Preview Dialog */}
            <Dialog open={textDialogOpen} onOpenChange={setTextDialogOpen}>
                <DialogContent className="sm:max-w-lg">
                    <DialogHeader>
                        <DialogTitle>Resumen Generado</DialogTitle>
                        <DialogDescription>
                            Revisa el resumen antes de copiarlo.
                        </DialogDescription>
                    </DialogHeader>
                    <div className="py-4">
                        <Textarea
                            value={generatedText}
                            readOnly
                            className="h-[300px] font-mono text-xs resize-none"
                        />
                    </div>
                    <DialogFooter>
                        <Button variant="secondary" className="min-h-11" onClick={() => setTextDialogOpen(false)}>Cerrar</Button>
                        <Button className="min-h-11" onClick={handleCopyText}>
                            <Copy className="mr-2 h-4 w-4" /> Copiar
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
        </div>
    );
}
