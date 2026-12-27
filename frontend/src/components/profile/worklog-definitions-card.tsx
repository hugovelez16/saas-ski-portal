"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useState } from "react";

import { WorklogDefinitionBuilder } from "@/components/admin/worklog-definition-builder";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Card, CardContent, CardDescription } from "@/components/ui/card";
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
            toast({ title: "Tipos de turno guardados" });
            // Se devuelve la promesa para que isPending dure hasta refrescar los datos.
            return Promise.all([
                queryClient.invalidateQueries({ queryKey: ["company", companyId] }),
                queryClient.invalidateQueries({ queryKey: ["worklogUsage", companyId] }),
                // Manager y PA tambien editan los tipos en la configuracion de la empresa: no debe quedar con datos antiguos.
                queryClient.invalidateQueries({ queryKey: ["companyManagerSettings", companyId] }),
                queryClient.invalidateQueries({ queryKey: ["companiesDetailed"] }),
                // Borrar un tipo limpia sus tarifas en el servidor: sin esto, el perfil reenviaria la clave borrada.
                queryClient.invalidateQueries({ queryKey: ["rates", companyId] }),
            ]);
        },
    });

    // Cerrado por defecto para que las tarifas queden a la vista; abierto si aun no hay tipos
    // (empresa recien creada), porque es el primer paso y no debe quedar escondido (#556).
    const hasDefinitions = Object.keys(worklogDefinitions).length > 0;

    // #597: el acordeon es controlado y el contenido, tras abrirse una vez, se queda montado y oculto al plegar;
    // asi un plus anadido y sin guardar no se pierde al plegar o cambiar de seccion.
    const [openItem, setOpenItem] = useState(hasDefinitions ? "" : "worklog-definitions");
    const [visited, setVisited] = useState(!hasDefinitions);
    const isOpen = openItem === "worklog-definitions";

    const handleOpenChange = (value: string) => {
        setOpenItem(value);
        if (value === "worklog-definitions") setVisited(true);
    };

    return (
        <Card>
            <Accordion type="single" collapsible value={openItem} onValueChange={handleOpenChange}>
                <AccordionItem value="worklog-definitions" className="border-b-0">
                    <AccordionTrigger className="px-6 text-base">Tipos de turno y pluses</AccordionTrigger>
                    <AccordionContent
                        className="pb-0"
                        forceMount={visited ? true : undefined}
                        hidden={!isOpen}
                    >
                        <CardDescription className="px-6 pb-4">
                            Crea o adapta los tipos de turno de tu empresa y sus pluses. El importe de cada plus se fija en Tarifas de la empresa, mas arriba; si falta, se avisa alli.
                        </CardDescription>
                        <CardContent className="space-y-4">
                            <WorklogDefinitionBuilder
                                initialValue={worklogDefinitions}
                                usage={usage}
                                saving={saveMutation.isPending}
                                onSave={(value) => saveMutation.mutate(value)}
                            />
                            {saveMutation.isPending && (
                                <p className="flex items-center text-sm text-slate-500" role="status">
                                    <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
                                    Guardando cambios...
                                </p>
                            )}
                        </CardContent>
                    </AccordionContent>
                </AccordionItem>
            </Accordion>
        </Card>
    );
}
