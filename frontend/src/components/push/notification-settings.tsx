"use client";

import * as React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Textarea } from "@/components/ui/textarea";
import { useToast } from "@/hooks/use-toast";
import { describeLoadError } from "@/lib/api";
import {
  NOTIFICATION_KINDS,
  getNotificationSettings,
  saveNotificationSettings,
  type NotificationKind,
  type NotificationMode,
  type NotificationSettings as NotificationSettingsData,
  type NotificationSettingsBody,
  type NotificationTemplate,
} from "@/lib/api/v2/notification-settings";

// Configuracion de notificaciones de turnos por empresa (issue #97). Solo la ven manager y PA actuando; el backend lo vuelve a comprobar.

const QUERY_KEY = "notification-settings";
const VARIABLES_PERMITIDAS = "{empresa}, {tipo}, {fecha_inicio}, {fecha_fin}";
const MENSAJE_MODULO_AUSENTE =
  "Esta empresa no tiene activo el módulo de notificaciones push. Activa este módulo para configurar y enviar avisos de turno.";


const ETIQUETAS_KIND: Record<NotificationKind, string> = {
  work_log_assigned: "Turno asignado",
  work_log_changed: "Turno modificado",
  work_log_cancelled: "Turno cancelado",
};

function extraerCuerpo(settings: NotificationSettingsData): NotificationSettingsBody {
  return {
    mode: settings.mode,
    email_fallback: settings.email_fallback,
    templates: settings.templates,
  };
}

interface FormularioProps {
  companyId: string;
  inicial: NotificationSettingsData;
}

function FormularioNotificaciones({ companyId, inicial }: FormularioProps) {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [borrador, setBorrador] = React.useState<NotificationSettingsBody>(() => extraerCuerpo(inicial));
  const [errorGuardado, setErrorGuardado] = React.useState<string | null>(null);

  const guardar = useMutation({
    mutationFn: (body: NotificationSettingsBody) => saveNotificationSettings(companyId, body),
    onSuccess: (guardada) => {
      setErrorGuardado(null);
      queryClient.setQueryData([QUERY_KEY, companyId], guardada);
      toast({ title: "Configuración de notificaciones guardada" });
    },
    onError: (error) => {
      // El 422 trae en `detail` las plantillas no admitidas (variable fuera de lista o importe).
      setErrorGuardado(describeLoadError(error, "No se pudo guardar la configuración de notificaciones."));
    },
  });

  const cambiarPlantilla = (kind: NotificationKind, campo: keyof NotificationTemplate, valor: string) => {
    setBorrador((previo) => ({
      ...previo,
      templates: {
        ...previo.templates,
        [kind]: { ...previo.templates[kind], [campo]: valor },
      },
    }));
  };

  const enviar = (evento: React.FormEvent<HTMLFormElement>) => {
    evento.preventDefault();
    guardar.mutate(borrador);
  };

  return (
    <form onSubmit={enviar} className="space-y-6">
      <div className="space-y-3">
        <Label>Modo de envío</Label>
        <RadioGroup
          value={borrador.mode}
          onValueChange={(valor) => setBorrador((previo) => ({ ...previo, mode: valor as NotificationMode }))}
          className="flex gap-6"
        >
          <div className="flex items-center gap-2">
            <RadioGroupItem value="automatico" id="notif-modo-automatico" />
            <Label htmlFor="notif-modo-automatico">Automático</Label>
          </div>
          <div className="flex items-center gap-2">
            <RadioGroupItem value="manual" id="notif-modo-manual" />
            <Label htmlFor="notif-modo-manual">Manual</Label>
          </div>
        </RadioGroup>
      </div>

      <div className="flex items-center gap-2">
        <Checkbox
          id="notif-email-respaldo"
          checked={borrador.email_fallback}
          onCheckedChange={(marcado) => setBorrador((previo) => ({ ...previo, email_fallback: marcado === true }))}
        />
        <Label htmlFor="notif-email-respaldo">Enviar también por correo electrónico como respaldo</Label>
      </div>

      <div className="space-y-4">
        <div className="space-y-1">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Plantillas de mensaje</h3>
          <p className="text-sm text-muted-foreground">
            Variables permitidas: {VARIABLES_PERMITIDAS}. No se admiten importes en el título ni en el cuerpo.
          </p>
        </div>

        {NOTIFICATION_KINDS.map((kind) => (
          <fieldset key={kind} className="space-y-3 rounded-md border p-4">
            <legend className="px-1 text-sm font-medium">{ETIQUETAS_KIND[kind]}</legend>
            <div className="space-y-2">
              <Label htmlFor={`notif-${kind}-titulo`}>Título</Label>
              <Input
                id={`notif-${kind}-titulo`}
                value={borrador.templates[kind].title}
                onChange={(evento) => cambiarPlantilla(kind, "title", evento.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor={`notif-${kind}-cuerpo`}>Cuerpo</Label>
              <Textarea
                id={`notif-${kind}-cuerpo`}
                value={borrador.templates[kind].body}
                onChange={(evento) => cambiarPlantilla(kind, "body", evento.target.value)}
              />
            </div>
          </fieldset>
        ))}
      </div>

      {errorGuardado && (
        <Alert variant="destructive">
          <AlertDescription>{errorGuardado}</AlertDescription>
        </Alert>
      )}

      <div className="flex justify-end">
        <Button type="submit" disabled={guardar.isPending}>
          {guardar.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
          Guardar notificaciones
        </Button>
      </div>
    </form>
  );
}

interface NotificationSettingsProps {
  companyId: string;
  moduleActive?: boolean;
  moduleLoading?: boolean;
}

/** Configuracion de avisos de turno de una empresa: modo, correo de respaldo y plantillas por tipo de aviso. */
export function NotificationSettings({
  companyId,
  moduleActive = true,
  moduleLoading = false,
}: NotificationSettingsProps) {
  const { data, isLoading, error } = useQuery({
    queryKey: [QUERY_KEY, companyId],
    queryFn: () => getNotificationSettings(companyId),
    enabled: moduleActive && !moduleLoading,
  });

  const cargando = moduleLoading || (moduleActive && isLoading);
  const moduloAusente = !moduleLoading && !moduleActive;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Notificaciones de turnos</CardTitle>
        <CardDescription>
          Configura los avisos que reciben los trabajadores cuando se les asigna, modifica o cancela un turno.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {cargando && (
          <div className="flex justify-center py-6">
            <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
          </div>
        )}

        {!cargando && moduloAusente && (
          <Alert>
            <AlertDescription>{MENSAJE_MODULO_AUSENTE}</AlertDescription>
          </Alert>
        )}

        {!cargando && !moduloAusente && error && (
          <Alert variant="destructive">
            <AlertDescription>
              {describeLoadError(error, "No se pudo cargar la configuración de notificaciones.")}
            </AlertDescription>
          </Alert>
        )}

        {!cargando && !moduloAusente && data && (
          <FormularioNotificaciones key={`${companyId}-${data.updated_at ?? "inicial"}`} companyId={companyId} inicial={data} />
        )}
      </CardContent>
    </Card>
  );
}
