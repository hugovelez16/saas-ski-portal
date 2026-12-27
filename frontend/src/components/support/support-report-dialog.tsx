"use client";

import { useId, useState, type FormEvent } from "react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { SupportErrorDetail } from "@/lib/api";
import { createSupportReport, type SupportReportCreate } from "@/lib/api/v2/support";

const SUBJECT_MAX = 200;
const DESCRIPTION_MAX = 5000;
const URL_MAX = 2000;
const RATE_LIMIT_MESSAGE = "Has alcanzado el límite de reportes por hora. Inténtalo más tarde.";
const GENERIC_ERROR_MESSAGE = "No se ha podido enviar el reporte. Inténtalo de nuevo.";

type SupportReportDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Si existe, el dialogo funciona en modo error; si no, en modo manual. */
  errorDetail?: SupportErrorDetail;
  errorTitle?: string;
};

/** URL de la pantalla actual sin query string ni hash. */
function currentUrl(): string {
  return (window.location.origin + window.location.pathname).slice(0, URL_MAX);
}

/** Solo las cinco claves tecnicas permitidas, omitiendo las vacias. */
function pickTechnicalDetail(detail: SupportErrorDetail): SupportErrorDetail {
  const picked: SupportErrorDetail = {};
  if (detail.endpoint !== undefined) picked.endpoint = detail.endpoint;
  if (detail.method !== undefined) picked.method = detail.method;
  if (detail.status !== undefined) picked.status = detail.status;
  if (detail.message !== undefined) picked.message = detail.message;
  if (detail.request_id !== undefined) picked.request_id = detail.request_id;
  return picked;
}

function statusOf(error: unknown): number | undefined {
  return (error as { response?: { status?: number } } | undefined)?.response?.status;
}

export function SupportReportDialog({
  open,
  onOpenChange,
  errorDetail,
  errorTitle,
}: SupportReportDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent dismissOutside="if-untouched">
        <SupportReportForm
          errorDetail={errorDetail}
          errorTitle={errorTitle}
          onClose={() => onOpenChange(false)}
        />
      </DialogContent>
    </Dialog>
  );
}

// El formulario solo existe mientras el dialogo esta abierto: al cerrarlo su
// estado se descarta y al reabrirlo empieza vacio.
function SupportReportForm({
  errorDetail,
  errorTitle,
  onClose,
}: {
  errorDetail?: SupportErrorDetail;
  errorTitle?: string;
  onClose: () => void;
}) {
  const subjectId = useId();
  const descriptionId = useId();
  const commentId = useId();

  const [subject, setSubject] = useState("");
  const [description, setDescription] = useState("");
  const [comment, setComment] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{ subject?: string; description?: string }>({});
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (sending) return;

    let body: SupportReportCreate;
    if (errorDetail !== undefined) {
      const trimmedComment = comment.trim();
      body = {
        type: "error",
        subject: errorTitle,
        description: trimmedComment || undefined,
        url: currentUrl(),
        technical_detail: pickTechnicalDetail(errorDetail),
      };
    } else {
      const errors = {
        subject: subject.trim() ? undefined : "El asunto es obligatorio",
        description: description.trim() ? undefined : "La descripción es obligatoria",
      };
      setFieldErrors(errors);
      if (errors.subject || errors.description) return;

      body = {
        type: "manual",
        subject: subject.trim(),
        description: description.trim(),
        url: currentUrl(),
      };
    }

    setSending(true);
    setSendError(null);
    try {
      await createSupportReport(body);
      setSent(true);
    } catch (error) {
      setSendError(statusOf(error) === 429 ? RATE_LIMIT_MESSAGE : GENERIC_ERROR_MESSAGE);
    } finally {
      setSending(false);
    }
  };

  if (sent) {
    return (
      <>
        <DialogHeader>
          <DialogTitle>Soporte</DialogTitle>
          <DialogDescription>El equipo de soporte revisará tu reporte.</DialogDescription>
        </DialogHeader>
        <p role="status" className="text-sm">
          Reporte enviado
        </p>
        <DialogFooter>
          <Button type="button" onClick={onClose}>
            Cerrar
          </Button>
        </DialogFooter>
      </>
    );
  }

  const isErrorMode = errorDetail !== undefined;

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <DialogHeader>
        <DialogTitle>{isErrorMode ? "Enviar error a soporte" : "Contactar con soporte"}</DialogTitle>
        <DialogDescription>
          {isErrorMode
            ? "Se enviarán los datos técnicos del error para su revisión."
            : "Describe el problema para que soporte pueda revisarlo."}
        </DialogDescription>
      </DialogHeader>

      {isErrorMode ? (
        <div className="space-y-2">
          <Label htmlFor={commentId}>Comentario (opcional)</Label>
          <Textarea
            id={commentId}
            rows={4}
            maxLength={DESCRIPTION_MAX}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
          />
        </div>
      ) : (
        <>
          <div className="space-y-2">
            <Label htmlFor={subjectId}>Asunto</Label>
            <Input
              id={subjectId}
              maxLength={SUBJECT_MAX}
              value={subject}
              aria-invalid={fieldErrors.subject ? true : undefined}
              onChange={(event) => setSubject(event.target.value)}
            />
            {fieldErrors.subject && (
              <p className="text-sm text-destructive">{fieldErrors.subject}</p>
            )}
          </div>
          <div className="space-y-2">
            <Label htmlFor={descriptionId}>Descripción</Label>
            <Textarea
              id={descriptionId}
              rows={5}
              maxLength={DESCRIPTION_MAX}
              value={description}
              aria-invalid={fieldErrors.description ? true : undefined}
              onChange={(event) => setDescription(event.target.value)}
            />
            {fieldErrors.description && (
              <p className="text-sm text-destructive">{fieldErrors.description}</p>
            )}
          </div>
        </>
      )}

      {sendError && (
        <p role="alert" className="text-sm text-destructive">
          {sendError}
        </p>
      )}

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          Cancelar
        </Button>
        <Button type="submit" disabled={sending}>
          {isErrorMode ? "Enviar a soporte" : "Enviar"}
        </Button>
      </DialogFooter>
    </form>
  );
}
