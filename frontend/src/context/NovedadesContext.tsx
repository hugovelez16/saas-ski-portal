"use client";

// Issue #614: estado compartido de "novedades vistas" y dialogo unico de novedades.
// Guarda en localStorage la version vista al abrir las novedades y expone
// hayNovedadesNuevas a todos sus consumidores (menu de escritorio, cajon movil,
// hoja Mas y version de la aplicacion).

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { NovedadesDialog } from "@/components/novedades-dialog";
import { APP_VERSION } from "@/lib/config";

export const NOVEDADES_VISTA_KEY = "novedades:ultima-version-vista";

type NovedadesContextValue = {
  abrirNovedades: () => void;
  hayNovedadesNuevas: boolean;
};

// Fuera del provider abrir no hace nada y nunca hay novedades nuevas.
const NovedadesContext = createContext<NovedadesContextValue>({
  abrirNovedades: () => {},
  hayNovedadesNuevas: false,
});

type EstadoVista = {
  // false hasta leer localStorage tras montar (evita discrepancias de hidratacion).
  leido: boolean;
  // false si localStorage no es legible: no hay punto.
  disponible: boolean;
  version: string | null;
};

export function NovedadesProvider({
  children,
  versionActual = APP_VERSION,
}: {
  children: ReactNode;
  versionActual?: string;
}) {
  const [abierto, setAbierto] = useState(false);
  const [vista, setVista] = useState<EstadoVista>({ leido: false, disponible: false, version: null });

  useEffect(() => {
    try {
      const guardada = window.localStorage.getItem(NOVEDADES_VISTA_KEY);
      setVista({ leido: true, disponible: true, version: guardada });
    } catch {
      setVista({ leido: true, disponible: false, version: null });
    }
  }, []);

  const abrirNovedades = useCallback(() => {
    setAbierto(true);
    try {
      window.localStorage.setItem(NOVEDADES_VISTA_KEY, versionActual);
    } catch {
      // Sin almacenamiento la marca se mantiene solo en memoria.
    }
    setVista((previo) => ({ ...previo, version: versionActual }));
  }, [versionActual]);

  const hayNovedadesNuevas =
    versionActual !== "dev" && vista.leido && vista.disponible && vista.version !== versionActual;

  const value = useMemo(
    () => ({ abrirNovedades, hayNovedadesNuevas }),
    [abrirNovedades, hayNovedadesNuevas],
  );

  return (
    <NovedadesContext.Provider value={value}>
      {children}
      <NovedadesDialog open={abierto} onOpenChange={setAbierto} versionActual={versionActual} />
    </NovedadesContext.Provider>
  );
}

export function useNovedades(): NovedadesContextValue {
  return useContext(NovedadesContext);
}
