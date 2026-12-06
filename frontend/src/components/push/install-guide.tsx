"use client";

import { useEffect, useState } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { detectPushEnvironment, type PushEnvironment } from "@/lib/push-platform";

// Issue #95: guia contextual para activar las notificaciones push.
// Prioridad: permiso denegado > iOS en otro navegador > iOS sin instalar > boton.
// La deteccion se hace en el cliente para no romper la hidratacion.

interface InstallGuideProps {
  onRequestPermission?: () => void;
}

export function InstallGuide({ onRequestPermission }: InstallGuideProps) {
  const [env, setEnv] = useState<PushEnvironment | null>(null);

  useEffect(() => {
    setEnv(detectPushEnvironment());
  }, []);

  if (env === null) {
    return null;
  }

  if (env.permission === "denied") {
    return (
      <Alert variant="destructive">
        <AlertTitle>Notificaciones bloqueadas</AlertTitle>
        <AlertDescription>
          <p>Has bloqueado las notificaciones para esta aplicación.</p>
          <p>Cómo reactivarlas</p>
          <p>
            Abre los ajustes del navegador o del sistema, busca los permisos de
            notificaciones de este sitio y cámbialos a permitir. En iPhone, ve a
            Ajustes, Notificaciones y localiza la aplicación.
          </p>
        </AlertDescription>
      </Alert>
    );
  }

  if (env.platform === "ios-other-browser") {
    return (
      <Alert>
        <AlertTitle>Abre esta página en Safari</AlertTitle>
        <AlertDescription>
          En iPhone, las notificaciones solo están disponibles desde Safari. Copia
          la dirección y ábrela en Safari.
        </AlertDescription>
      </Alert>
    );
  }

  if (env.platform === "ios-safari" && !env.installed) {
    return (
      <Alert>
        <AlertTitle>Instala la aplicación en tu iPhone</AlertTitle>
        <AlertDescription>
          <ol className="list-decimal space-y-1 pl-5">
            <li>Pulsa el botón Compartir en Safari.</li>
            <li>
              Elige <strong>Añadir a pantalla de inicio</strong>.
            </li>
            <li>
              Abre la aplicación desde el icono nuevo y vuelve a pulsar Activar
              notificaciones.
            </li>
          </ol>
        </AlertDescription>
      </Alert>
    );
  }

  return (
    <Alert>
      <AlertTitle>Notificaciones</AlertTitle>
      <AlertDescription>
        <p>Recibe avisos de tu escuela de esquí en este dispositivo.</p>
        <Button type="button" onClick={onRequestPermission}>
          Activar notificaciones
        </Button>
      </AlertDescription>
    </Alert>
  );
}
