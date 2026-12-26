"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";

import { WorklogDefinitionBuilder } from "@/components/admin/worklog-definition-builder";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useToast } from "@/hooks/use-toast";
import { getWorklogDefinitionsUsage, updateWorklogDefinitions } from "@/lib/api/companies";

interface WorklogDefinitionsCardProps {
    companyId: string;
    worklogDefinitions: Record<string, any>;
}

/**
 * Edicion de tipos de turno y pluses de la empresa activa (#466).
 * La visibilidad la decide la pagina de perfil con `permissions.canEditWorklogDefinitions`;
 * el backend vuelve a validar el permiso en PUT /v2/companies/:id/worklog-definitions.
 */
export function WorklogDefinitionsCard({ companyId, worklogDefinitions }: WorklogDefinitionsCardProps) {
    const { toast } = useToast();
    const queryClient = useQueryClient();

    const { data: usage } = useQuery({
        queryKey: ["worklogUsage", companyId],
        queryFn: () => getWorklogDefinitionsUsage(companyId),
    });

    // Sin onError: el interceptor global de la API ya muestra el error.
    const saveMutation = useMutation({
        mutationFn: (value: Record<string, any>) => updateWorklogDefinitions(companyId, value),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ["company", companyId] });
            queryClient.invalidateQueries({ queryKey: ["worklogUsage", companyId] });
            // Manager y PA tambien editan los tipos en la configuracion de la empresa: no debe quedar con datos antiguos.
            queryClient.invalidateQueries({ queryKey: ["companyManagerSettings", companyId] });
            queryClient.invalidateQueries({ queryKey: ["companiesDetailed"] });
            // Borrar un tipo limpia sus tarifas en el servidor: sin esto, el perfil reenviaria la clave borrada.
            queryClient.invalidateQueries({ queryKey: ["rates", companyId] });
            toast({ title: "Tipos de turno guardados" });
        },
    });

    return (
        <Card>
            <CardHeader>
                <CardTitle>Tipos de turno y pluses</CardTitle>
                <CardDescription>
                    Crea o adapta los tipos de turno de tu empresa y sus pluses. El importe de cada plus se fija en Tarifas de la empresa, mas abajo; si falta, se avisa alli.
                </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
                <WorklogDefinitionBuilder
                    initialValue={worklogDefinitions}
                    usage={usage}
                    onSave={(value) => saveMutation.mutate(value)}
                />
                {saveMutation.isPending && (
                    <p className="flex items-center text-sm text-slate-500" role="status">
                        <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
                        Guardando cambios...
                    </p>
                )}
            </CardContent>
        </Card>
    );
}
