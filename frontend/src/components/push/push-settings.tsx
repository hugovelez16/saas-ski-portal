"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useToast } from "@/hooks/use-toast";
import {
  deletePushSubscription,
  getVapidPublicKey,
  listPushSubscriptions,
  sendTestPush,
  subscribePush,
} from "@/lib/api/push";

// Clave de localStorage con el id de la suscripcion de este dispositivo (lo usa AuthContext al salir).
const STORAGE_KEY = "push_subscription_id";
const LISTA_KEY = ["push", "suscripciones"] as const;

/** Convierte la clave publica VAPID (base64url) en el Uint8Array que pide pushManager.subscribe. */
function claveVapidABytes(base64url: string): Uint8Array<ArrayBuffer> {
  const relleno = "=".repeat((4 - (base64url.length % 4)) % 4);
  const base64 = (base64url + relleno).replace(/-/g, "+").replace(/_/g, "/");
  const binario = atob(base64);
  const bytes = new Uint8Array(binario.length);
  for (let i = 0; i < binario.length; i++) {
    bytes[i] = binario.charCodeAt(i);
  }
  return bytes;
}

function navegadorSoportaPush(): boolean {
  return (
    typeof window !== "undefined" &&
    "Notification" in window &&
    "PushManager" in window &&
    "serviceWorker" in navigator
  );
}

async function leerSuscripcionNavegador(): Promise<PushSubscription | null> {
  const registration = await navigator.serviceWorker.ready;
  return registration.pushManager.getSubscription();
}

function formatearFecha(valor: string): string {
  const fecha = new Date(valor);
  return Number.isNaN(fecha.getTime())
    ? valor
    : fecha.toLocaleString("es-ES", { dateStyle: "medium", timeStyle: "short" });
}

/** Gestiona las notificaciones push del dispositivo actual y la lista de dispositivos del usuario. */
export function PushSettings() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [soportado, setSoportado] = useState<boolean | null>(null);
  const [permiso, setPermiso] = useState<NotificationPermission>("default");
  const [suscrito, setSuscrito] = useState(false);
  const [suscripcionNavegador, setSuscripcionNavegador] = useState<PushSubscription | null>(null);
  const [contextoSeguro, setContextoSeguro] = useState(true);
  // Evita repetir el re-registro de una suscripcion huerfana en bucle (un intento por montaje).
  const reRegistroIntentado = useRef(false);

  // Estado del navegador: solo en cliente, porque Notification y serviceWorker no existen en el servidor.
  useEffect(() => {
    let activo = true;
    // El contexto seguro se evalua antes del soporte: en http sin localhost faltan las APIs y no debe verse "no admite push".
    const seguro = window.isSecureContext;
    setContextoSeguro(seguro);
    const soporte = navegadorSoportaPush();
    setSoportado(soporte);
    // Sin contexto seguro (HTTPS o localhost) no hay service worker: no se consulta serviceWorker.ready.
    if (!seguro || !soporte) return;
    setPermiso(Notification.permission);
    leerSuscripcionNavegador()
      .then((suscripcion) => {
        if (!activo) return;
        setSuscrito(suscripcion !== null);
        setSuscripcionNavegador(suscripcion);
      })
      .catch(() => {
        if (!activo) return;
        setSuscrito(false);
        setSuscripcionNavegador(null);
      });
    return () => {
      activo = false;
    };
  }, []);

  const {
    data: dispositivos = [],
    isLoading: cargandoLista,
    isError: errorLista,
  } = useQuery({
    queryKey: LISTA_KEY,
    queryFn: listPushSubscriptions,
    enabled: soportado === true && contextoSeguro,
  });

  // Issue #441: el navegador tiene suscripcion pero el servidor no la conoce (id local ausente de la lista).
  // Se re-registra con las claves de esa suscripcion, una sola vez por montaje.
  useEffect(() => {
    if (reRegistroIntentado.current) return;
    if (!suscripcionNavegador || cargandoLista || errorLista) return;
    let idLocal: string | null = null;
    try {
      idLocal = localStorage.getItem(STORAGE_KEY);
    } catch {
      idLocal = null;
    }
    if (idLocal && dispositivos.some((dispositivo) => dispositivo.id === idLocal)) return;

    reRegistroIntentado.current = true;
    const json = suscripcionNavegador.toJSON();
    const endpoint = json.endpoint;
    const p256dh = json.keys?.p256dh;
    const auth = json.keys?.auth;
    if (!endpoint || !p256dh || !auth) {
      setSuscrito(false);
      return;
    }
    const registrar = async () => {
      try {
        const { id } = await subscribePush({ endpoint, p256dh, auth });
        localStorage.setItem(STORAGE_KEY, id);
        queryClient.invalidateQueries({ queryKey: LISTA_KEY });
      } catch {
        // Sin registro en el servidor el dispositivo no recibe avisos: se ofrece Activar.
        setSuscrito(false);
      }
    };
    void registrar();
  }, [suscripcionNavegador, cargandoLista, errorLista, dispositivos, queryClient]);

  const activar = useMutation({
    mutationFn: async (): Promise<string | null> => {
      const resultado = await Notification.requestPermission();
      setPermiso(resultado);
      if (resultado !== "granted") return null;

      const clave = await getVapidPublicKey();
      const registration = await navigator.serviceWorker.ready;
      const suscripcion = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: claveVapidABytes(clave),
      });
      try {
        const json = suscripcion.toJSON();
        const p256dh = json.keys?.p256dh;
        const auth = json.keys?.auth;
        if (!suscripcion.endpoint || !p256dh || !auth) {
          throw new Error("La suscripcion del navegador no trae claves");
        }
        const { id } = await subscribePush({ endpoint: suscripcion.endpoint, p256dh, auth });
        localStorage.setItem(STORAGE_KEY, id);
        return id;
      } catch (error) {
        // Sin registro en el servidor no se deja una suscripcion huerfana en el navegador.
        await suscripcion.unsubscribe().catch(() => undefined);
        throw error;
      }
    },
    onSuccess: (id) => {
      if (!id) return;
      setSuscrito(true);
      queryClient.invalidateQueries({ queryKey: LISTA_KEY });
      toast({
        title: "Notificaciones activadas",
        description: "Este dispositivo recibirá avisos de la plataforma.",
      });
    },
    onError: () => {
      toast({
        variant: "destructive",
        title: "No se pudieron activar las notificaciones",
        description: "Inténtalo de nuevo en unos minutos.",
      });
    },
  });

  const probar = useMutation({
    mutationFn: sendTestPush,
    onSuccess: ({ sent, failed }) => {
      toast({
        variant: sent > 0 ? "default" : "destructive",
        title: sent > 0 ? "Prueba enviada" : "No se pudo enviar la prueba",
        description: `Enviadas: ${sent}. Fallidas: ${failed}.`,
      });
    },
    onError: () => {
      toast({
        variant: "destructive",
        title: "No se pudo enviar la prueba",
        description: "Inténtalo de nuevo en unos minutos.",
      });
    },
  });

  const borrar = useMutation({
    mutationFn: async (id: string) => {
      await deletePushSubscription(id);
      return id;
    },
    onSuccess: async (id) => {
      if (localStorage.getItem(STORAGE_KEY) === id) {
        // Es este dispositivo: se da de baja tambien la suscripcion del navegador.
        localStorage.removeItem(STORAGE_KEY);
        const suscripcion = await leerSuscripcionNavegador().catch(() => null);
        await suscripcion?.unsubscribe().catch(() => undefined);
        // Ya no hay suscripcion que re-registrar: evita que el efecto la vuelva a dar de alta.
        setSuscripcionNavegador(null);
        setSuscrito(false);
      }
      queryClient.invalidateQueries({ queryKey: LISTA_KEY });
      toast({ title: "Dispositivo eliminado" });
    },
    onError: () => {
      toast({
        variant: "destructive",
        title: "No se pudo eliminar el dispositivo",
        description: "Inténtalo de nuevo en unos minutos.",
      });
    },
  });

  if (soportado === null) {
    return null;
  }

  if (!contextoSeguro) {
    return <p className="text-sm text-slate-600">Las notificaciones necesitan HTTPS</p>;
  }

  if (!soportado) {
    return (
      <p className="text-sm text-slate-600">
        Este navegador no admite notificaciones push.
      </p>
    );
  }

  const bloqueado = permiso === "denied";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        {suscrito ? (
          <>
            <p className="text-sm text-slate-700">Este dispositivo recibe notificaciones.</p>
            <Button
              variant="outline"
              onClick={() => probar.mutate()}
              disabled={probar.isPending}
            >
              {probar.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
              Enviar prueba
            </Button>
          </>
        ) : (
          <>
            <p className="text-sm text-slate-700">
              {bloqueado
                ? "Las notificaciones están bloqueadas en el navegador. Desbloquéalas en la configuración del sitio para activarlas."
                : "Activa las notificaciones para recibir avisos en este dispositivo."}
            </p>
            <Button
              onClick={() => activar.mutate()}
              disabled={bloqueado || activar.isPending}
            >
              {activar.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
              Activar
            </Button>
          </>
        )}
      </div>

      <div className="space-y-2">
        <h3 className="text-sm font-medium text-slate-900">Dispositivos suscritos</h3>
        {cargandoLista ? (
          <p className="text-sm text-slate-500">Cargando dispositivos...</p>
        ) : dispositivos.length === 0 ? (
          <p className="text-sm text-slate-500">No hay dispositivos suscritos.</p>
        ) : (
          <ul className="divide-y divide-slate-200 rounded-md border border-slate-200">
            {dispositivos.map((dispositivo) => (
              <li
                key={dispositivo.id}
                className="flex min-w-0 items-center justify-between gap-3 px-3 py-2"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm text-slate-800">
                    {dispositivo.userAgent || "Dispositivo sin nombre"}
                  </p>
                  <p className="text-xs text-slate-500">
                    Alta: {formatearFecha(dispositivo.createdAt)}
                  </p>
                </div>
                <Button
                  variant="ghost"
                  size="icon"
                  className="min-h-11 min-w-11 shrink-0"
                  aria-label="Eliminar dispositivo"
                  onClick={() => borrar.mutate(dispositivo.id)}
                  disabled={borrar.isPending}
                >
                  <Trash2 className="h-4 w-4" />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
