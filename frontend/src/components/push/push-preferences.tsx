"use client";

import * as React from "react";
import { Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/context/AuthContext";
import { useUnsavedChanges } from "@/hooks/use-unsaved-changes";
import { describeLoadError } from "@/lib/api";
import {
  getPushPreferences,
  savePushPreferences,
  type PushPreferences as PushPreferencesData,
  type PushPreferencesInput,
  type QuietHours,
} from "@/lib/api/push";

// Preferencias de avisos push por usuario y empresa (issue #99). El backend decide el envio;
// aqui solo se editan y se muestran. La invitacion se muestra una sola vez por usuario y empresa.

const ZONAS_HORARIAS = ["Europe/Madrid", "Atlantic/Canary", "Europe/Lisbon", "Europe/London", "UTC"];
const ZONA_POR_DEFECTO = "Europe/Madrid";
const CLAVE_INVITACION = "push-invitation-seen";

interface Borrador {
  pushEnabled: boolean;
  pushWorkLogs: boolean;
  pushBroadcasts: boolean;
  inicio: string;
  fin: string;
  zona: string;
}

type Silencio = { ok: true; quietHours: QuietHours | null } | { ok: false; mensaje: string };

function borradorDesde(prefs: PushPreferencesData): Borrador {
  return {
    pushEnabled: prefs.pushEnabled,
    pushWorkLogs: prefs.pushWorkLogs,
    pushBroadcasts: prefs.pushBroadcasts,
    inicio: prefs.quietHours?.start ?? "",
    fin: prefs.quietHours?.end ?? "",
    zona: prefs.quietHours?.timezone ?? ZONA_POR_DEFECTO,
  };
}

function entradaDesde(prefs: PushPreferencesData): PushPreferencesInput {
  return {
    pushEnabled: prefs.pushEnabled,
    pushWorkLogs: prefs.pushWorkLogs,
    pushBroadcasts: prefs.pushBroadcasts,
    quietHours: prefs.quietHours,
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

function claveInvitacion(userId: string, companyId: string): string {
  return `${CLAVE_INVITACION}:${userId}:${companyId}`;
}

function invitacionVista(userId: string, companyId: string): boolean {
  try {
    return localStorage.getItem(claveInvitacion(userId, companyId)) !== null;
  } catch {
    return false;
  }
}

function marcarInvitacionVista(userId: string, companyId: string): void {
  try {
    localStorage.setItem(claveInvitacion(userId, companyId), "1");
  } catch {
    // Sin almacenamiento disponible la invitacion puede repetirse; no debe romper la pantalla.
  }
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

interface PushPreferencesProps {
  companyId: string;
  userId: string;
}

/** Preferencias de avisos push del usuario en la empresa indicada: tipos, interruptor general y horas de silencio. */
export function PushPreferences({ companyId, userId }: PushPreferencesProps) {
  const [prefs, setPrefs] = React.useState<PushPreferencesData | null>(null);
  const [borrador, setBorrador] = React.useState<Borrador | null>(null);
  const [cargando, setCargando] = React.useState(true);
  const [guardando, setGuardando] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [mensaje, setMensaje] = React.useState<string | null>(null);

  // Se recarga al cambiar de usuario o de empresa.
  React.useEffect(() => {
    let activo = true;
    setCargando(true);
    setError(null);
    setMensaje(null);
    getPushPreferences(companyId)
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
  }, [companyId, userId]);

  const guardado = prefs ? borradorDesde(prefs) : null;
  const dirty =
    borrador !== null &&
    guardado !== null &&
    (Object.keys(guardado) as (keyof Borrador)[]).some((campo) => borrador[campo] !== guardado[campo]);
  useUnsavedChanges(dirty);

  const cambiar = <K extends keyof Borrador>(campo: K, valor: Borrador[K]) => {
    setBorrador((previo) => (previo ? { ...previo, [campo]: valor } : previo));
  };

  const guardar = async (entrada: PushPreferencesInput) => {
    setGuardando(true);
    setError(null);
    setMensaje(null);
    try {
      const guardadas = await savePushPreferences(companyId, entrada);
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
      pushWorkLogs: borrador.pushWorkLogs,
      pushBroadcasts: borrador.pushBroadcasts,
      quietHours: silencio.quietHours,
    });
  };

  // Baja en un clic: guarda solo pushEnabled=false sobre lo ya guardado, sin confirmacion.
  const desactivar = () => {
    if (!prefs) return;
    void guardar({ ...entradaDesde(prefs), pushEnabled: false });
  };

  const quitarSilencio = () => {
    setBorrador((previo) => (previo ? { ...previo, inicio: "", fin: "" } : previo));
    setError(null);
    setMensaje(null);
  };

  if (!prefs || !borrador) {
    return (
      <p
        role={error ? "alert" : undefined}
        className="text-sm text-slate-500"
      >
        {cargando ? "Cargando preferencias..." : error}
      </p>
    );
  }

  return (
    <form onSubmit={enviar} className="space-y-6">
      <div className="space-y-4">
        <FilaInterruptor
          id="push-general"
          etiqueta="Recibir notificaciones"
          descripcion="Interruptor general. Si lo desactivas no recibirás ningún aviso en tus dispositivos."
          checked={borrador.pushEnabled}
          onCheckedChange={(valor) => cambiar("pushEnabled", valor)}
        />
        <FilaInterruptor
          id="push-work-logs"
          etiqueta="Avisos de turno"
          descripcion="Turnos asignados, modificados o cancelados, y recordatorio antes de cada turno."
          checked={borrador.pushWorkLogs}
          disabled={!borrador.pushEnabled}
          onCheckedChange={(valor) => cambiar("pushWorkLogs", valor)}
        />
        <FilaInterruptor
          id="push-broadcasts"
          etiqueta="Difusiones"
          descripcion="Mensajes que la dirección envía a todo el equipo o a una lista de personas."
          checked={borrador.pushBroadcasts}
          disabled={!borrador.pushEnabled}
          onCheckedChange={(valor) => cambiar("pushBroadcasts", valor)}
        />
      </div>

      <fieldset className="min-w-0 space-y-3 border-t border-slate-200 pt-4">
        <legend className="text-sm font-medium text-slate-900">Horas de silencio</legend>
        <p className="text-sm text-slate-500">
          Durante este tramo no se envían avisos. Los pendientes llegan al terminar el silencio.
        </p>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <div className="min-w-0 space-y-1">
            <Label htmlFor="push-silencio-inicio">Inicio de silencio</Label>
            <Input
              id="push-silencio-inicio"
              type="time"
              value={borrador.inicio}
              onChange={(evento) => cambiar("inicio", evento.target.value)}
            />
          </div>
          <div className="min-w-0 space-y-1">
            <Label htmlFor="push-silencio-fin">Fin de silencio</Label>
            <Input
              id="push-silencio-fin"
              type="time"
              value={borrador.fin}
              onChange={(evento) => cambiar("fin", evento.target.value)}
            />
          </div>
          <div className="min-w-0 space-y-1">
            <Label htmlFor="push-silencio-zona">Zona horaria</Label>
            <select
              id="push-silencio-zona"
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
        {prefs.pushEnabled && (
          <Button type="button" variant="outline" onClick={desactivar} disabled={guardando}>
            Desactivar notificaciones
          </Button>
        )}
      </div>

      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      {mensaje && <p role="status" className="text-sm text-slate-600">{mensaje}</p>}
    </form>
  );
}

interface PushInvitationProps {
  companyId: string;
  userId: string;
}

/** Invitacion a activar los avisos tras el primer login. Se muestra una sola vez por usuario y empresa. */
export function PushInvitation({ companyId, userId }: PushInvitationProps) {
  const { user } = useAuth();
  const soloLectura = Boolean(user?.isReadOnlyView);
  const [prefs, setPrefs] = React.useState<PushPreferencesData | null>(null);
  const [visible, setVisible] = React.useState(false);
  const [guardando, setGuardando] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    // En modo solo lectura no se invita ni se piden preferencias.
    if (soloLectura) return;
    let activo = true;
    setPrefs(null);
    setVisible(false);
    setError(null);
    getPushPreferences(companyId)
      .then((cargadas) => {
        if (!activo) return;
        setPrefs(cargadas);
        setVisible(!cargadas.pushEnabled && !invitacionVista(userId, companyId));
      })
      .catch(() => {
        // Sin preferencias no se invita: la pantalla de perfil muestra el estado real.
      });
    return () => {
      activo = false;
    };
  }, [companyId, userId, soloLectura]);

  if (soloLectura || !visible || !prefs) return null;

  const descartar = () => {
    marcarInvitacionVista(userId, companyId);
    setVisible(false);
  };

  const activar = async () => {
    marcarInvitacionVista(userId, companyId);
    setGuardando(true);
    setError(null);
    try {
      await savePushPreferences(companyId, { ...entradaDesde(prefs), pushEnabled: true });
      setVisible(false);
    } catch (err) {
      setError(describeLoadError(err, "No se pudieron activar los avisos. Puedes hacerlo desde tu perfil."));
    } finally {
      setGuardando(false);
    }
  };

  return (
    <div className="mb-3 rounded-lg border border-indigo-100 bg-indigo-50 px-3 py-1.5">
      <div className="flex items-center gap-2">
        <p className="min-w-0 flex-1 text-xs leading-4 text-indigo-900 sm:text-sm">Avisos de turno. Actívalos aquí y en tu Perfil.</p>
        <Button className="min-h-11 shrink-0 px-3" onClick={() => void activar()} disabled={guardando}>
          {guardando && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
          Activar
        </Button>
        <Button variant="ghost" className="min-h-11 shrink-0 px-2" onClick={descartar} disabled={guardando}>
          Ahora no
        </Button>
      </div>
      {error && <p role="alert" className="text-xs text-red-600">{error}</p>}
    </div>
  );
}
