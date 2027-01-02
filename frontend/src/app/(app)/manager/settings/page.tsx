"use client";

import { useAuth } from "@/context/AuthContext";
import { useQuery } from "@tanstack/react-query";
import { getCompany } from "@/lib/api/companies";
import { CompanyConfigurationTab } from "@/components/admin/company-configuration-tab";
import { Card, CardContent } from "@/components/ui/card";
import { Loader2 } from "lucide-react";
import { usePermissions } from "@/hooks/use-permissions";
import { NotificationSettings } from "@/components/push/notification-settings";

export default function ManagerSettingsPage() {
    const { user, loading: authLoading } = useAuth();
    const selectedCompanyId = user?.activeCompanyId;

    const { data: company, isLoading: isLoadingCompany } = useQuery({
        queryKey: ["company", selectedCompanyId],
        queryFn: () => getCompany(selectedCompanyId as string),
        enabled: !!selectedCompanyId,
    });

    // Con null no se consulta la empresa activa; solo interesa el rol de plataforma.
    const { isPlatformAdmin, role, isReadOnlyView } = usePermissions(company ?? null);
    // Solo el manager de la empresa; en suplantacion no se ofrecen (solo lectura, R-ACC-66).
    const puedeVerNotificaciones = role === "manager" && !isReadOnlyView;

    if (authLoading || (isLoadingCompany && selectedCompanyId)) {
        return (
            <div className="flex h-[50vh] items-center justify-center">
                <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
            </div>
        );
    }

    if (!selectedCompanyId) {
        return (
            <div className="p-6">
                <Card className="bg-yellow-50 border-yellow-200 dark:bg-yellow-950/20 dark:border-yellow-900/50">
                    <CardContent className="pt-6 text-yellow-800 dark:text-yellow-200">
                        No se ha seleccionado ninguna empresa. Por favor, selecciona una empresa activa para ver su configuración.
                    </CardContent>
                </Card>
            </div>
        );
    }

    if (!company) {
        return (
            <div className="p-6">
                <Card>
                    <CardContent className="pt-6 text-muted-foreground">
                        No se encontró la información de la empresa seleccionada.
                    </CardContent>
                </Card>
            </div>
        );
    }

    return (
        <div className="p-6 space-y-6">
            <div>
                <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100">Configuración de Escuela</h1>
                <p className="text-muted-foreground text-sm">
                    {isPlatformAdmin
                        ? "Gestiona los ajustes de empresa, tipos de turno, impuestos y ajustes de plataforma."
                        : "Gestiona los tipos de turno, impuestos y ajustes de tu empresa."}
                </p>
            </div>

            <CompanyConfigurationTab key={company.id} company={company} />

            {puedeVerNotificaciones && <NotificationSettings companyId={company.id} />}
        </div>
    );
}
