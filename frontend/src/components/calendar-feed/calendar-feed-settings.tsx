"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/hooks/use-toast";
import {
  createCalendarFeedToken,
  getCalendarFeedStatus,
  revokeCalendarFeedToken,
} from "@/lib/api/v2/calendar-feed";

type Confirmacion = "regenerar" | "revocar";

function formatearFecha(valor: string): string {
  const fecha = new Date(valor);
  return Number.isNaN(fecha.getTime())
    ? valor
    : fecha.toLocaleString("es-ES", { dateStyle: "medium", timeStyle: "short" });
}

/**
 * Enlace iCal de solo lectura con los turnos del usuario en la empresa activa (issue #128).
 * La URL completa solo existe en el estado local tras generar o regenerar; nunca se cachea.
 */
export function CalendarFeedSettings({ companyName }: { companyName?: string | null }) {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const { user } = useAuth();
  // La URL se guarda junto a la empresa a la que pertenece: al cambiar de empresa deja de mostrarse.
  const [urlGenerada, setUrlGenerada] = useState<{ companyId: string; url: string } | null>(null);
  const [confirmacion, setConfirmacion] = useState<Confirmacion | null>(null);

  const companyId = user?.activeCompanyId ?? null;
  const soloLectura = Boolean(user?.isImpersonated || user?.viewAs);
  const puedeGestionar = companyId !== null && !soloLectura;
  const claveEstado = ["calendar-feed", companyId] as const;
  const url = companyId !== null && urlGenerada?.companyId === companyId ? urlGenerada.url : null;

  const { data: estado, isLoading, isError } = useQuery({
    queryKey: claveEstado,
    queryFn: getCalendarFeedStatus,
    enabled: puedeGestionar,
  });

  useEffect(() => {
    if (isError) {
      toast({
        variant: "destructive",
        title: "No se pudo cargar el calendario",
        description: "Inténtalo de nuevo en unos minutos.",
      });
    }
  }, [isError, toast]);

  // Sirve tanto para generar como para regenerar: el backend invalida el token anterior.
  const generar = useMutation({
    mutationFn: createCalendarFeedToken,
    onSuccess: (creado) => {
      if (companyId !== null) {
        setUrlGenerada({ companyId, url: `${window.location.origin}${creado.urlPath}` });
      }
      queryClient.invalidateQueries({ queryKey: claveEstado });
    },
    onError: () => {
      toast({
        variant: "destructive",
        title: "No se pudo generar el enlace",
        description: "Inténtalo de nuevo en unos minutos.",
      });
    },
  });

  const revocar = useMutation({
    mutationFn: revokeCalendarFeedToken,
    onSuccess: () => {
      setUrlGenerada(null);
      queryClient.invalidateQueries({ queryKey: claveEstado });
      toast({ title: "Enlace revocado" });
    },
    onError: () => {
      toast({
        variant: "destructive",
        title: "No se pudo revocar el enlace",
        description: "Inténtalo de nuevo en unos minutos.",
      });
    },
  });

  const ocupado = generar.isPending || revocar.isPending;

  async function copiar() {
    if (!url) return;
    try {
      await navigator.clipboard.writeText(url);
      toast({ title: "Enlace copiado" });
    } catch {
      toast({
        variant: "destructive",
        title: "No se pudo copiar el enlace",
        description: "Selecciona el campo y copia el enlace manualmente.",
      });
    }
  }

  function confirmar() {
    if (confirmacion === "regenerar") generar.mutate();
    if (confirmacion === "revocar") revocar.mutate();
    setConfirmacion(null);
  }

  let contenido: ReactNode;
  if (companyId === null) {
    contenido = (
      <p className="text-sm text-slate-600">
        Selecciona una empresa para ver o gestionar su enlace de calendario.
      </p>
    );
  } else if (soloLectura) {
    contenido = (
      <p className="text-sm text-slate-600">
        Estás en modo de solo lectura: el enlace no se puede gestionar mientras se suplanta o se ve como otro rol.
      </p>
    );
  } else if (isLoading) {
    contenido = <p className="text-sm text-slate-500">Cargando estado del calendario...</p>;
  } else if (isError) {
    contenido = <p className="text-sm text-slate-500">No se pudo cargar el estado del calendario.</p>;
  } else if (estado?.active) {
    contenido = (
      <div className="space-y-4">
        <p className="text-sm text-slate-700">
          {estado.createdAt
            ? `Enlace activo desde ${formatearFecha(estado.createdAt)}.`
            : "Enlace activo."}
        </p>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            onClick={() => setConfirmacion("regenerar")}
            disabled={ocupado}
          >
            {generar.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
            Regenerar enlace
          </Button>
          <Button
            variant="destructive"
            onClick={() => setConfirmacion("revocar")}
            disabled={ocupado}
          >
            {revocar.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
            Revocar enlace
          </Button>
        </div>
      </div>
    );
  } else {
    contenido = (
      <div className="space-y-4">
        <p className="text-sm text-slate-700">Todavía no hay enlace para esta empresa.</p>
        <Button onClick={() => generar.mutate()} disabled={ocupado}>
          {generar.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
          Generar enlace
        </Button>
      </div>
    );
  }

  const gestionable = puedeGestionar && estado !== undefined;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Calendario de turnos</CardTitle>
        <CardDescription>
          Cada empresa tiene su propio enlace. Para gestionar el de otra empresa, cambia de empresa.
          El enlace es privado: quien lo tenga puede ver tus turnos.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {companyName && (
          <p className="text-sm font-medium text-slate-900">Empresa: {companyName}</p>
        )}
        {contenido}

        {gestionable && url && (
          <div className="space-y-2 rounded-md border border-slate-200 p-3">
            <div className="flex flex-wrap gap-2">
              <Input
                readOnly
                value={url}
                aria-label="Enlace del calendario"
                className="min-w-0 flex-1 font-mono text-xs"
                onFocus={(evento) => evento.currentTarget.select()}
              />
              <Button variant="outline" onClick={copiar}>
                Copiar
              </Button>
            </div>
            <p className="text-xs text-amber-700">
              El enlace solo se muestra una vez. Guárdalo ahora; si lo pierdes, genera uno nuevo.
            </p>
          </div>
        )}

        {gestionable && (
          <Dialog
            open={confirmacion !== null}
            onOpenChange={(abierto) => {
              if (!abierto) setConfirmacion(null);
            }}
          >
            <DialogContent variant="alert">
              <DialogHeader>
                <DialogTitle>
                  {confirmacion === "revocar" ? "Revocar enlace" : "Regenerar enlace"}
                </DialogTitle>
                <DialogDescription>
                  {confirmacion === "revocar"
                    ? "Las aplicaciones que usen este enlace dejarán de ver tus turnos."
                    : "El enlace actual dejará de funcionar y las aplicaciones que lo usen tendrán que usar el nuevo."}
                </DialogDescription>
              </DialogHeader>
              <DialogFooter>
                <Button variant="outline" onClick={() => setConfirmacion(null)}>
                  Cancelar
                </Button>
                <Button
                  variant={confirmacion === "revocar" ? "destructive" : "default"}
                  onClick={confirmar}
                >
                  Confirmar
                </Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>
        )}
      </CardContent>
    </Card>
  );
}
