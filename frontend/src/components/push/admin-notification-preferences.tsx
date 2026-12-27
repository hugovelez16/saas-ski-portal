"use client";

import * as React from "react";
import { Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/context/AuthContext";
import { useUnsavedChanges } from "@/hooks/use-unsaved-changes";
import { describeLoadError } from "@/lib/api";
import {
  getAdminNotificationPreferences,
  saveAdminNotificationPreferences,
  type AdminNotificationPreferences as AdminPreferencesData,
  type AdminNotificationPreferencesInput,
} from "@/lib/api/admin-notification-preferences";
import type { QuietHours } from "@/lib/api/push";

// Avisos de plataforma del administrador (issue #468). Solo para rol admin, fuera de la suplantacion
// y del modo "ver como" (el backend responde 403 en ese modo). La validacion de horas de silencio
// es la misma que en PushPreferences.

const ZONAS_HORARIAS = ["Europe/Madrid", "Atlantic/Canary", "Europe/Lisbon", "Europe/London", "UTC"];
const ZONA_POR_DEFECTO = "Europe/Madrid";

interface Borrador {
  pushEnabled: boolean;
  pushSupportReports: boolean;
  pushRegistrations: boolean;
  pushOperationalAlerts: boolean;
  emailSupportReports: boolean;
  emailOperationalAlerts: boolean;
  inicio: string;
  fin: string;
  zona: string;
}

type Silencio = { ok: true; quietHours: QuietHours | null } | { ok: false; mensaje: string };

function borradorDesde(prefs: AdminPreferencesData): Borrador {
  return {
    pushEnabled: prefs.pushEnabled,
    pushSupportReports: prefs.pushSupportReports,
    pushRegistrations: prefs.pushRegistrations,
    pushOperationalAlerts: prefs.pushOperationalAlerts,
    emailSupportReports: prefs.emailSupportReports,
    emailOperationalAlerts: prefs.emailOperationalAlerts,
    inicio: prefs.quietHours?.start ?? "",
    fin: prefs.quietHours?.end ?? "",
    zona: prefs.quietHours?.timezone ?? ZONA_POR_DEFECTO,
  };
}

function silencioDesde(borrador: Borrador): Silencio {
  const { inicio, fin, zona } = borrador;
  if (!inicio && !fin) return { ok: true, quietHours: null };
  if (!inicio || !fin) {
    return { ok: false, mensaje: "Indica el inicio y el fin de silencio, o deja ambos vacíos." };
  }
  if (inicio === fin) {
    return { ok: false, mensaje: "El inicio y el fin de silencio no pueden coincidir." };
  }
  return { ok: true, quietHours: { start: inicio, end: fin, timezone: zona } };
}

interface FilaInterruptorProps {
  id: string;
  etiqueta: string;
  descripcion: string;
  checked: boolean;
  disabled?: boolean;
  onCheckedChange: (valor: boolean) => void;
}

function FilaInterruptor({ id, etiqueta, descripcion, checked, disabled, onCheckedChange }: FilaInterruptorProps) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0 space-y-0.5">
        <Label htmlFor={id} className="text-sm font-medium">
          {etiqueta}
        </Label>
        <p className="text-sm text-slate-500">{descripcion}</p>
      </div>
      {/* Checkbox nativo con rol switch: el Switch de shadcn (Radix) necesita ResizeObserver, que jsdom no trae. */}
      <input
        id={id}
        type="checkbox"
        role="switch"
        checked={checked}
        disabled={disabled}
        onChange={(evento) => onCheckedChange(evento.target.checked)}
        className="mt-1 h-5 w-5 shrink-0 cursor-pointer accent-indigo-600 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2"
      />
    </div>
  );
}

/** Avisos de plataforma del administrador (soporte, registros, alertas operativas y correo). Solo rol admin. */
export function AdminNotificationPreferences() {
  const { user } = useAuth();
  const esAdmin = user?.role === "admin" && !user?.isImpersonated;
  const soloLectura = Boolean(user?.isReadOnlyView);
  const pideDatos = esAdmin && !soloLectura;
  const [prefs, setPrefs] = React.useState<AdminPreferencesData | null>(null);
  const [borrador, setBorrador] = React.useState<Borrador | null>(null);
  const [cargando, setCargando] = React.useState(true);
  const [guardando, setGuardando] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [mensaje, setMensaje] = React.useState<string | null>(null);

  React.useEffect(() => {
    // Sin permiso o en modo "ver como" no se piden datos.
    if (!pideDatos) return;
    let activo = true;
    setCargando(true);
    setError(null);
    setMensaje(null);
    getAdminNotificationPreferences()
      .then((cargadas) => {
        if (!activo) return;
        setPrefs(cargadas);
        setBorrador(borradorDesde(cargadas));
      })
      .catch((err: unknown) => {
        if (activo) {
          setError(describeLoadError(err, "No se pudieron cargar tus preferencias de notificaciones."));
        }
      })
      .finally(() => {
        if (activo) setCargando(false);
      });
    return () => {
      activo = false;
    };
  }, [pideDatos, user?.id]);

  const guardado = prefs ? borradorDesde(prefs) : null;
  const dirty =
    pideDatos &&
    borrador !== null &&
    guardado !== null &&
    (Object.keys(guardado) as (keyof Borrador)[]).some((campo) => borrador[campo] !== guardado[campo]);
  useUnsavedChanges(dirty);

  if (!esAdmin) return null;

  const cambiar = <K extends keyof Borrador>(campo: K, valor: Borrador[K]) => {
    setBorrador((previo) => (previo ? { ...previo, [campo]: valor } : previo));
  };

  const guardar = async (entrada: AdminNotificationPreferencesInput) => {
    setGuardando(true);
    setError(null);
    setMensaje(null);
    try {
      const guardadas = await saveAdminNotificationPreferences(entrada);
      setPrefs(guardadas);
      setBorrador(borradorDesde(guardadas));
      setMensaje("Preferencias guardadas.");
    } catch (err) {
      setError(describeLoadError(err, "No se pudieron guardar tus preferencias."));
    } finally {
      setGuardando(false);
    }
  };

  const enviar = (evento: React.FormEvent<HTMLFormElement>) => {
    evento.preventDefault();
    if (!borrador) return;
    const silencio = silencioDesde(borrador);
    if (!silencio.ok) {
      setMensaje(null);
      setError(silencio.mensaje);
      return;
    }
    void guardar({
      pushEnabled: borrador.pushEnabled,
      pushSupportReports: borrador.pushSupportReports,
      pushRegistrations: borrador.pushRegistrations,
      pushOperationalAlerts: borrador.pushOperationalAlerts,
      emailSupportReports: borrador.emailSupportReports,
      emailOperationalAlerts: borrador.emailOperationalAlerts,
      quietHours: silencio.quietHours,
    });
  };

  const quitarSilencio = () => {
    setBorrador((previo) => (previo ? { ...previo, inicio: "", fin: "" } : previo));
    setError(null);
    setMensaje(null);
  };

  const cabecera = (
    <CardHeader>
      <CardTitle>Avisos de plataforma</CardTitle>
      <CardDescription>
        Avisos del servicio para administradores: soporte, registros y alertas operativas.
      </CardDescription>
    </CardHeader>
  );

  if (soloLectura) {
    return (
      <Card>
        {cabecera}
        <CardContent>
          <p role="note" className="rounded-md border border-slate-200 bg-slate-50 p-3 text-sm text-slate-700">
            Estás en modo ver como. Las preferencias de avisos de plataforma solo se pueden consultar y cambiar
            con tu propia sesión.
          </p>
        </CardContent>
      </Card>
    );
  }

  if (!prefs || !borrador) {
    return (
      <Card>
        {cabecera}
        <CardContent>
          <p role={error ? "alert" : undefined} className="text-sm text-slate-500">
            {cargando ? "Cargando preferencias..." : error}
          </p>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      {cabecera}
      <CardContent>
        <form onSubmit={enviar} className="space-y-6">
          <div className="space-y-4">
            <FilaInterruptor
              id="admin-push-general"
              etiqueta="Recibir notificaciones push"
              descripcion="Interruptor general de los avisos push de plataforma. Si lo desactivas no recibirás avisos push."
              checked={borrador.pushEnabled}
              onCheckedChange={(valor) => cambiar("pushEnabled", valor)}
            />
            <FilaInterruptor
              id="admin-push-soporte"
              etiqueta="Reportes de soporte"
              descripcion="Nuevos reportes de soporte enviados por las empresas."
              checked={borrador.pushSupportReports}
              disabled={!borrador.pushEnabled}
              onCheckedChange={(valor) => cambiar("pushSupportReports", valor)}
            />
            <FilaInterruptor
              id="admin-push-registros"
              etiqueta="Registros"
              descripcion="Nuevos registros de empresas y cuentas en la plataforma."
              checked={borrador.pushRegistrations}
              disabled={!borrador.pushEnabled}
              onCheckedChange={(valor) => cambiar("pushRegistrations", valor)}
            />
            <FilaInterruptor
              id="admin-push-alertas"
              etiqueta="Alertas operativas"
              descripcion="Incidencias operativas que requieren atención de la plataforma."
              checked={borrador.pushOperationalAlerts}
              disabled={!borrador.pushEnabled}
              onCheckedChange={(valor) => cambiar("pushOperationalAlerts", valor)}
            />
            <FilaInterruptor
              id="admin-correo-soporte"
              etiqueta="Correo de soporte"
              descripcion="Recibe por correo los reportes de soporte."
              checked={borrador.emailSupportReports}
              onCheckedChange={(valor) => cambiar("emailSupportReports", valor)}
            />
            <FilaInterruptor
              id="admin-correo-alertas"
              etiqueta="Correo de alertas operativas"
              descripcion="Recibe por correo las alertas operativas."
              checked={borrador.emailOperationalAlerts}
              onCheckedChange={(valor) => cambiar("emailOperationalAlerts", valor)}
            />
          </div>

          <fieldset className="min-w-0 space-y-3 border-t border-slate-200 pt-4">
            <legend className="text-sm font-medium text-slate-900">Horas de silencio</legend>
            <p className="text-sm text-slate-500">
              Durante este tramo los avisos push esperan a que termine el silencio. Las alertas críticas llegan al momento.
            </p>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <div className="min-w-0 space-y-1">
                <Label htmlFor="admin-silencio-inicio">Inicio de silencio</Label>
                <Input
                  id="admin-silencio-inicio"
                  type="time"
                  value={borrador.inicio}
                  onChange={(evento) => cambiar("inicio", evento.target.value)}
                />
              </div>
              <div className="min-w-0 space-y-1">
                <Label htmlFor="admin-silencio-fin">Fin de silencio</Label>
                <Input
                  id="admin-silencio-fin"
                  type="time"
                  value={borrador.fin}
                  onChange={(evento) => cambiar("fin", evento.target.value)}
                />
              </div>
              <div className="min-w-0 space-y-1">
                <Label htmlFor="admin-silencio-zona">Zona horaria</Label>
                <select
                  id="admin-silencio-zona"
                  value={borrador.zona}
                  onChange={(evento) => cambiar("zona", evento.target.value)}
                  className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                >
                  {ZONAS_HORARIAS.map((zona) => (
                    <option key={zona} value={zona}>
                      {zona}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            {prefs.quietHours && (
              <div>
                <Button
                  type="button"
                  variant="outline"
                  onClick={quitarSilencio}
                  disabled={guardando}
                  className="min-h-11"
                >
                  Quitar horas de silencio
                </Button>
              </div>
            )}
          </fieldset>

          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={!dirty || guardando}>
              {guardando && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
              Guardar preferencias
            </Button>
          </div>

          {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
          {mensaje && <p role="status" className="text-sm text-slate-600">{mensaje}</p>}
        </form>
      </CardContent>
    </Card>
  );
}
