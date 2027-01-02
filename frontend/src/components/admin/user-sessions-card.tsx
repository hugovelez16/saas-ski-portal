"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { es } from "date-fns/locale";
import { Loader2 } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { useToast } from "@/hooks/use-toast";
import { describeLoadError } from "@/lib/api";
import {
    listUserSessions,
    revokeAllUserSessions,
    revokeUserSession,
    type UserSessionV2,
} from "@/lib/api/v2/users";

const DEVICE_FALLBACK = "Dispositivo desconocido";

function formatDate(iso: string): string {
    return format(new Date(iso), "Pp", { locale: es });
}

function sessionStatus(session: UserSessionV2): "Activa" | "Revocada" | "Caducada" {
    if (session.is_active) return "Activa";
    if (session.revoked_at) return "Revocada";
    return "Caducada";
}

interface UserSessionsCardProps {
    userId: string;
}

export function UserSessionsCard({ userId }: UserSessionsCardProps) {
    const queryClient = useQueryClient();
    const { toast } = useToast();
    const { confirm, confirmDialog } = useConfirm();
    const [actionError, setActionError] = useState<string | null>(null);
    const queryKey = ["user-sessions", userId];

    // Cada GET deja un registro de auditoria: no se repite solo al volver a la ventana o a la red.
    const sessionsQuery = useQuery({
        queryKey,
        queryFn: () => listUserSessions(userId),
        refetchOnWindowFocus: false,
        refetchOnReconnect: false,
    });

    const refreshSessions = () => queryClient.invalidateQueries({ queryKey });

    const revokeOne = useMutation({
        mutationFn: (sessionId: string) => revokeUserSession(userId, sessionId),
        onMutate: () => setActionError(null),
        onSuccess: () => {
            toast({ title: "Sesión cerrada" });
            void refreshSessions();
        },
        onError: (error) => setActionError(describeLoadError(error, "No se pudo cerrar la sesión.")),
    });

    const revokeAll = useMutation({
        mutationFn: () => revokeAllUserSessions(userId),
        onMutate: () => setActionError(null),
        onSuccess: () => {
            toast({ title: "Sesiones cerradas" });
            void refreshSessions();
        },
        onError: (error) => setActionError(describeLoadError(error, "No se pudieron cerrar las sesiones.")),
    });

    const busy = revokeOne.isPending || revokeAll.isPending;
    const sessions = sessionsQuery.data ?? [];
    const activeCount = sessions.filter((session) => session.is_active).length;

    const handleRevokeOne = async (session: UserSessionV2) => {
        const ok = await confirm({
            title: "Cerrar sesión",
            description: `Se cerrará la sesión de ${session.device_name ?? DEVICE_FALLBACK}. Si el usuario la tiene abierta, podrá seguir usándola hasta 30 minutos.`,
            confirmLabel: "Cerrar sesión",
            destructive: true,
        });
        if (ok) revokeOne.mutate(session.id);
    };

    const handleRevokeAll = async () => {
        const ok = await confirm({
            title: "Cerrar todas las sesiones",
            description: `Se cerrarán todas las sesiones activas de este usuario (${activeCount}). Cerrar una sesión impide renovarla; el acceso ya abierto puede durar hasta 30 minutos.`,
            confirmLabel: "Cerrar todas",
            destructive: true,
        });
        if (ok) revokeAll.mutate();
    };

    return (
        <Card>
            <CardHeader>
                <CardTitle>Sesiones</CardTitle>
                <CardDescription>
                    Cerrar una sesión impide renovarla; el acceso ya abierto puede durar hasta 30 minutos.
                </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
                {sessionsQuery.isLoading && (
                    <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        Cargando sesiones...
                    </p>
                )}

                {sessionsQuery.isError && (
                    <div role="alert" className="space-y-2">
                        <p className="text-sm text-destructive">
                            {describeLoadError(sessionsQuery.error, "No se pudieron cargar las sesiones.")}
                        </p>
                        <Button variant="outline" size="sm" onClick={() => {
                            setActionError(null);
                            void sessionsQuery.refetch();
                        }}>
                            Reintentar
                        </Button>
                    </div>
                )}

                {sessionsQuery.isSuccess && sessions.length === 0 && (
                    <p className="text-sm text-muted-foreground">No hay sesiones registradas</p>
                )}

                {sessionsQuery.isSuccess && sessions.length > 0 && (
                    <>
                        {activeCount > 0 && (
                            <div className="flex justify-end">
                                <Button
                                    variant="destructive"
                                    size="sm"
                                    disabled={busy}
                                    onClick={() => void handleRevokeAll()}
                                >
                                    Cerrar todas
                                </Button>
                            </div>
                        )}

                        <ul className="divide-y rounded-md border">
                            {sessions.map((session) => {
                                const deviceName = session.device_name ?? DEVICE_FALLBACK;
                                const status = sessionStatus(session);
                                return (
                                    <li key={session.id} className="flex min-w-0 flex-col gap-2 p-3 sm:flex-row sm:items-center sm:justify-between">
                                        <div className="min-w-0 space-y-1 text-sm">
                                            <p className="flex flex-wrap items-center gap-2 font-medium">
                                                <span data-sensitive className="min-w-0 break-words">{deviceName}</span>
                                                <Badge variant={status === "Activa" ? "default" : "outline"}>{status}</Badge>
                                            </p>
                                            <p className="text-muted-foreground">
                                                IP: <span data-sensitive className="break-all">{session.ip_address ?? "Desconocida"}</span>
                                            </p>
                                            <p className="text-muted-foreground">Creada: {formatDate(session.created_at)}</p>
                                            <p className="text-muted-foreground">Última actividad: {formatDate(session.last_active)}</p>
                                            {session.revoked_at && (
                                                <p className="text-muted-foreground">Revocada: {formatDate(session.revoked_at)}</p>
                                            )}
                                        </div>
                                        {session.is_active && (
                                            <Button
                                                variant="outline"
                                                size="sm"
                                                disabled={busy}
                                                aria-label={`Cerrar sesión de ${deviceName}`}
                                                onClick={() => void handleRevokeOne(session)}
                                                className="shrink-0"
                                            >
                                                Cerrar sesión
                                            </Button>
                                        )}
                                    </li>
                                );
                            })}
                        </ul>
                    </>
                )}

                {actionError && (
                    <p role="alert" className="text-sm text-destructive">{actionError}</p>
                )}
            </CardContent>
            {confirmDialog}
        </Card>
    );
}
