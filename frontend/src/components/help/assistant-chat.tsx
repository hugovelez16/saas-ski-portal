"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { askAssistant, ASSISTANT_MAX_QUESTION } from "@/lib/api/v2/assistant";
import type { AssistantMessage } from "@/lib/api/v2/types";

export { ASSISTANT_NAME } from "@/lib/assistant-name";

const GENERIC_ERROR = "No se ha podido obtener respuesta. Intentalo de nuevo.";
const RATE_LIMIT_LATER = "Has alcanzado el limite de preguntas. Vuelve a intentarlo mas tarde.";
const UNAVAILABLE = "El asistente no esta disponible en este momento. Intentalo mas tarde.";

type HttpErrorLike = {
    response?: { status?: number; headers?: Record<string, string> };
};

/** Traduce el error de la peticion a un texto para el usuario. */
function errorMessage(error: unknown): string {
    const response = (error as HttpErrorLike | null)?.response;
    if (response?.status === 429) {
        const raw = response.headers?.["retry-after"];
        const seconds = raw?.trim() ? Number(raw) : NaN;
        if (Number.isFinite(seconds) && seconds >= 0) {
            return `Has alcanzado el limite de preguntas. Vuelve a intentarlo en ${seconds} segundos.`;
        }
        return RATE_LIMIT_LATER;
    }
    if (response?.status === 503) return UNAVAILABLE;
    return GENERIC_ERROR;
}

/** Chat de ayuda. El estado vive solo en memoria: al salir de la pagina se pierde. */
export function AssistantChat() {
    // Solo intercambios completados: es el historial que se envia al backend.
    const [history, setHistory] = useState<AssistantMessage[]>([]);
    // Pregunta en curso o fallida; se muestra en la conversacion hasta que hay respuesta.
    const [pending, setPending] = useState<string | null>(null);
    const [draft, setDraft] = useState("");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const send = async () => {
        const question = draft.trim();
        if (!question || loading) return;

        setDraft("");
        setPending(question);
        setError(null);
        setLoading(true);
        try {
            const answer = await askAssistant(question, history);
            setHistory((prev) => [
                ...prev,
                { role: "user", content: question },
                { role: "assistant", content: answer },
            ]);
            setPending(null);
        } catch (err) {
            setError(errorMessage(err));
        } finally {
            setLoading(false);
        }
    };

    return (
        <section className="flex flex-col gap-4">
            <div className="flex min-h-[240px] flex-col gap-3 rounded-lg border border-slate-200 bg-white p-4">
                {history.length === 0 && pending === null && (
                    <p className="text-sm text-slate-500">
                        Escribe una pregunta sobre cómo usar la aplicación.
                    </p>
                )}
                {history.map((turn, index) => (
                    <div
                        key={index}
                        className={
                            turn.role === "user"
                                ? "max-w-[85%] self-end rounded-lg bg-slate-900 px-3 py-2 text-slate-50"
                                : "max-w-[85%] self-start rounded-lg bg-slate-100 px-3 py-2 text-slate-900"
                        }
                    >
                        <p className="whitespace-pre-wrap text-sm">{turn.content}</p>
                    </div>
                ))}
                {pending !== null && (
                    <div className="max-w-[85%] self-end rounded-lg bg-slate-900 px-3 py-2 text-slate-50">
                        <p className="whitespace-pre-wrap text-sm">{pending}</p>
                    </div>
                )}
                {loading && <p className="text-sm text-slate-500">Pensando...</p>}
                {error !== null && (
                    <div role="alert" className="text-sm text-red-700">
                        {error}
                    </div>
                )}
            </div>

            <form
                className="flex flex-col gap-2"
                onSubmit={(event) => {
                    event.preventDefault();
                    void send();
                }}
            >
                <Textarea
                    aria-label="Pregunta"
                    maxLength={ASSISTANT_MAX_QUESTION}
                    rows={3}
                    placeholder="Escribe tu pregunta"
                    value={draft}
                    onChange={(event) => setDraft(event.target.value)}
                />
                <div className="flex justify-end">
                    <Button type="submit" disabled={loading || draft.trim() === ""}>
                        Enviar
                    </Button>
                </div>
            </form>
        </section>
    );
}
