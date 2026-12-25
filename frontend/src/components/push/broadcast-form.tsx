"use client";

import * as React from "react";
import { useMutation, useQuery } from "@tanstack/react-query";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Textarea } from "@/components/ui/textarea";
import { describeLoadError } from "@/lib/api";
import { BroadcastRateLimitError, sendBroadcast, type BroadcastRecipients } from "@/lib/api/push";
import { listMembers } from "@/lib/api/v2/members";

// Difusion de avisos del manager a todo el equipo o a una seleccion de miembros activos (issue #98, F3).
// El backend vuelve a validar destinatarios, longitudes y limite por hora; aqui solo se evita el viaje inutil.

export const TITULO_MAX = 80;
export const CUERPO_MAX = 240;

const MENSAJE_LIMITE =
  "Has alcanzado el límite de difusiones por hora para esta empresa. Inténtalo más tarde.";
const MENSAJE_ERROR_GENERICO = "No se pudo enviar el aviso. Inténtalo de nuevo.";

type ModoDestinatarios = "todos" | "seleccion";

interface Errores {
  titulo?: string;
  cuerpo?: string;
  destinatarios?: string;
}

interface FormularioBroadcastProps {
  companyId: string;
}

function nombreMiembro(
  nombre: string | null | undefined,
  apellidos: string | null | undefined,
  email: string | undefined,
  userId: string,
): string {
  return [nombre, apellidos].filter(Boolean).join(" ") || email || userId;
}

export function BroadcastForm({ companyId }: FormularioBroadcastProps) {
  const [titulo, setTitulo] = React.useState("");
  const [cuerpo, setCuerpo] = React.useState("");
  const [modo, setModo] = React.useState<ModoDestinatarios>("todos");
  const [seleccionados, setSeleccionados] = React.useState<string[]>([]);
  const [errores, setErrores] = React.useState<Errores>({});
  const [errorEnvio, setErrorEnvio] = React.useState<string | null>(null);
  const [exito, setExito] = React.useState<string | null>(null);

  const { data: miembros = [], isLoading: cargandoMiembros, error: errorMiembros } = useQuery({
    queryKey: ["broadcast-members", companyId],
    queryFn: () => listMembers(companyId, { is_active: true }),
    enabled: !!companyId,
  });

  const miembrosActivos = miembros.filter((miembro) => miembro.is_active && miembro.user);

  const enviar = useMutation({
    mutationFn: (destinatarios: BroadcastRecipients) =>
      sendBroadcast(companyId, { recipients: destinatarios, title: titulo.trim(), body: cuerpo.trim() }),
    onSuccess: ({ eventCount }) => {
      setErrorEnvio(null);
      setExito(eventCount === 1 ? "Se ha encolado 1 aviso." : `Se han encolado ${eventCount} avisos.`);
      setTitulo("");
      setCuerpo("");
      setSeleccionados([]);
    },
    onError: (error) => {
      setExito(null);
      setErrorEnvio(
        error instanceof BroadcastRateLimitError ? MENSAJE_LIMITE : describeLoadError(error, MENSAJE_ERROR_GENERICO),
      );
    },
  });

  const alEnviar = (evento: React.FormEvent<HTMLFormElement>) => {
    evento.preventDefault();
    setExito(null);
    setErrorEnvio(null);

    const nuevosErrores: Errores = {};
    const tituloLimpio = titulo.trim();
    const cuerpoLimpio = cuerpo.trim();

    if (!tituloLimpio) nuevosErrores.titulo = "El título es obligatorio.";
    else if (tituloLimpio.length > TITULO_MAX) nuevosErrores.titulo = `El título admite como máximo ${TITULO_MAX} caracteres.`;

    if (!cuerpoLimpio) nuevosErrores.cuerpo = "El cuerpo es obligatorio.";
    else if (cuerpoLimpio.length > CUERPO_MAX) nuevosErrores.cuerpo = `El cuerpo admite como máximo ${CUERPO_MAX} caracteres.`;

    if (modo === "seleccion" && seleccionados.length === 0) {
      nuevosErrores.destinatarios = "Selecciona al menos un miembro.";
    }

    setErrores(nuevosErrores);
    if (Object.keys(nuevosErrores).length > 0) return;

    enviar.mutate(modo === "todos" ? "all" : seleccionados);
  };

  const alternarMiembro = (userId: string, marcado: boolean) => {
    setSeleccionados((previos) =>
      marcado ? [...previos, userId] : previos.filter((id) => id !== userId),
    );
  };

  const tituloVista = titulo.trim() || "Título del aviso";
  const cuerpoVista = cuerpo.trim() || "Cuerpo del aviso";

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <form onSubmit={alEnviar} className="space-y-6" noValidate>
        <div className="space-y-2">
          <Label htmlFor="broadcast-titulo">Título</Label>
          <Input
            id="broadcast-titulo"
            value={titulo}
            onChange={(evento) => setTitulo(evento.target.value)}
            aria-invalid={Boolean(errores.titulo)}
          />
          <p className="text-xs text-muted-foreground">
            {titulo.length}/{TITULO_MAX} caracteres
          </p>
          {errores.titulo && <p className="text-sm text-destructive">{errores.titulo}</p>}
        </div>

        <div className="space-y-2">
          <Label htmlFor="broadcast-cuerpo">Cuerpo del aviso</Label>
          <Textarea
            id="broadcast-cuerpo"
            value={cuerpo}
            onChange={(evento) => setCuerpo(evento.target.value)}
            aria-invalid={Boolean(errores.cuerpo)}
          />
          <p className="text-xs text-muted-foreground">
            {cuerpo.length}/{CUERPO_MAX} caracteres
          </p>
          {errores.cuerpo && <p className="text-sm text-destructive">{errores.cuerpo}</p>}
        </div>

        <fieldset className="space-y-3">
          <legend className="text-sm font-medium">Destinatarios</legend>
          <RadioGroup
            value={modo}
            onValueChange={(valor) => setModo(valor as ModoDestinatarios)}
            className="flex gap-6"
          >
            <div className="flex items-center gap-2">
              <RadioGroupItem value="todos" id="broadcast-todos" />
              <Label htmlFor="broadcast-todos">Todo el equipo</Label>
            </div>
            <div className="flex items-center gap-2">
              <RadioGroupItem value="seleccion" id="broadcast-seleccion" />
              <Label htmlFor="broadcast-seleccion">Seleccionar miembros</Label>
            </div>
          </RadioGroup>

          {modo === "seleccion" && (
            <div className="space-y-2 rounded-md border p-4">
              {cargandoMiembros && <p className="text-sm text-muted-foreground">Cargando miembros...</p>}
              {errorMiembros && (
                <p className="text-sm text-destructive" data-sensitive>
                  {describeLoadError(errorMiembros, "No se pudieron cargar los miembros.")}
                </p>
              )}
              {!cargandoMiembros && !errorMiembros && miembrosActivos.length === 0 && (
                <p className="text-sm text-muted-foreground">No hay miembros activos en la empresa.</p>
              )}
              {miembrosActivos.map((miembro) => {
                const userId = miembro.user_id;
                const etiqueta = nombreMiembro(
                  miembro.user?.first_name,
                  miembro.user?.last_name,
                  miembro.user?.email,
                  userId,
                );
                return (
                  <div key={userId} className="flex items-center gap-2">
                    <Checkbox
                      id={`broadcast-miembro-${userId}`}
                      checked={seleccionados.includes(userId)}
                      onCheckedChange={(marcado) => alternarMiembro(userId, marcado === true)}
                    />
                    <Label htmlFor={`broadcast-miembro-${userId}`} data-sensitive>{etiqueta}</Label>
                  </div>
                );
              })}
            </div>
          )}
          {errores.destinatarios && <p className="text-sm text-destructive">{errores.destinatarios}</p>}
        </fieldset>

        {errorEnvio && (
          <Alert variant="destructive">
            <AlertDescription data-sensitive>{errorEnvio}</AlertDescription>
          </Alert>
        )}
        {exito && (
          <Alert>
            <AlertDescription>{exito}</AlertDescription>
          </Alert>
        )}

        <Button type="submit" disabled={enviar.isPending}>
          Enviar aviso
        </Button>
      </form>

      <Card>
        <CardHeader>
          <CardTitle>Vista previa</CardTitle>
          <CardDescription>Así verán el aviso los destinatarios en su dispositivo.</CardDescription>
        </CardHeader>
        <CardContent>
          <div data-testid="broadcast-preview" className="rounded-md border bg-slate-50 p-4 dark:bg-slate-900">
            <p className="font-medium text-slate-900 dark:text-slate-100 break-words" data-sensitive>{tituloVista}</p>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-300 break-words whitespace-pre-line" data-sensitive>{cuerpoVista}</p>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
