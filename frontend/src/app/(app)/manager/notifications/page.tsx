"use client";

import { useAuth } from "@/context/AuthContext";
import { useQuery } from "@tanstack/react-query";
import { getCompany } from "@/lib/api/companies";
import { BroadcastForm } from "@/components/push/broadcast-form";
import { Card, CardContent } from "@/components/ui/card";
// Issue #645: esqueleto de tarjeta durante la carga.
import { CardSkeleton } from "@/components/ui/skeletons";
import { usePermissions } from "@/hooks/use-permissions";

// Avisos del manager al equipo (issue #98, F3). Solo manager de la empresa y PA; en suplantacion no se envia.
export default function ManagerNotificationsPage() {
    const { user, loading: authLoading } = useAuth();
    const selectedCompanyId = user?.activeCompanyId;

    const { data: company, isLoading: isLoadingCompany } = useQuery({
        queryKey: ["company", selectedCompanyId],
        queryFn: () => getCompany(selectedCompanyId as string),
        enabled: !!selectedCompanyId,
    });

    // Con null no se consulta la empresa activa; solo interesa el rol.
    const { isPlatformAdmin, role, isReadOnlyView } = usePermissions(company ?? null);
    const puedeEnviar = !isReadOnlyView && (isPlatformAdmin || role === "manager");

    if (authLoading || (isLoadingCompany && selectedCompanyId)) {
        return (
            // Issue #645: esqueleto de tarjeta en lugar de spinner.
            <div className="flex h-[50vh] items-center justify-center p-4">
                <CardSkeleton className="w-full max-w-md" />
            </div>
        );
    }

    if (!selectedCompanyId) {
        return (
            <div className="p-6">
                <Card className="bg-yellow-50 border-yellow-200 dark:bg-yellow-950/20 dark:border-yellow-900/50">
                    <CardContent className="pt-6 text-yellow-800 dark:text-yellow-200">
                        No se ha seleccionado ninguna empresa. Selecciona una empresa activa para enviar avisos.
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

    if (!puedeEnviar) {
        return (
            <div className="p-6">
                <Card>
                    <CardContent className="pt-6 text-muted-foreground">
                        {isReadOnlyView
                            ? "En modo suplantación (solo lectura) no se pueden enviar avisos."
                            : "Solo el gestor de la empresa puede enviar avisos al equipo."}
                    </CardContent>
                </Card>
            </div>
        );
    }

    return (
        <div className="p-6 space-y-6">
            <div>
                <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100">Avisos al equipo</h1>
                <p className="text-sm text-muted-foreground">
                    Envía un aviso a todo el equipo o a una selección de miembros activos. No incluyas importes ni datos personales.
                </p>
            </div>
            <BroadcastForm companyId={selectedCompanyId} />
        </div>
    );
}
