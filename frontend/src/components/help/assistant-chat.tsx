"use client";

import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { Send } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useVisualViewport } from "@/hooks/use-visual-viewport";
import { askAssistant, ASSISTANT_MAX_QUESTION } from "@/lib/api/v2/assistant";
import type { AssistantMessage } from "@/lib/api/v2/types";

export { ASSISTANT_NAME } from "@/lib/assistant-name";

const GENERIC_ERROR = "No se ha podido obtener respuesta. Intentalo de nuevo.";
const RATE_LIMIT_LATER = "Has alcanzado el limite de preguntas. Vuelve a intentarlo mas tarde.";
const UNAVAILABLE = "El asistente no esta disponible en este momento. Intentalo mas tarde.";
const WELCOME = "¿En qué puedo ayudarte?";
const EXAMPLE_QUESTIONS = [
    "¿Cómo registro una jornada?",
    "¿Cómo cambio de empresa?",
    "¿Dónde veo mis turnos?",
] as const;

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
    const logRef = useRef<HTMLDivElement>(null);
    const { height: viewportHeight, offsetTop, keyboardOpen } = useVisualViewport();

    // Con el teclado abierto, la pagina no debe desplazarse: la cabecera y la barra se quedan fijas.
    useEffect(() => {
        if (keyboardOpen && offsetTop > 0) {
            window.scrollTo(0, 0);
        }
    }, [keyboardOpen, offsetTop]);

    // Auto-scroll al final del historial al llegar mensajes.
    useEffect(() => {
        const log = logRef.current;
        if (log && typeof log.scrollTo === "function") {
            log.scrollTo({ top: log.scrollHeight });
        } else if (log) {
            log.scrollTop = log.scrollHeight;
        }
    }, [history, pending, loading, error]);

    // Con texto explicito (ejemplos) se envia esa pregunta y el borrador no se toca.
    const send = async (text?: string) => {
        if (loading) return;
        const question = (text ?? draft).trim();
        if (!question) return;

        if (text === undefined) setDraft("");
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

    const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
        // Enter envia; Shift+Enter inserta salto de linea. Ignora la confirmacion de IME.
        if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            void send();
        }
    };

    return (
        <section
            data-tutorial="assistant-chat"
            className="flex h-[calc(100dvh-12rem)] min-h-[360px] flex-col gap-3"
            style={{
                ...(viewportHeight !== null ? { height: `calc(${viewportHeight}px - 12rem)` } : {}),
                ...(keyboardOpen ? { minHeight: 0 } : {}),
            }}
        >
            <div
                ref={logRef}
                role="log"
                aria-live="polite"
                className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto rounded-lg border border-slate-200 bg-white p-4"
            >
                <div data-role="assistant" className="max-w-[85%] self-start rounded-lg bg-slate-100 px-3 py-2 text-slate-900">
                    <p className="whitespace-pre-wrap text-sm">{WELCOME}</p>
                    <div className="mt-2 flex flex-col items-start gap-2">
                        {EXAMPLE_QUESTIONS.map((example) => (
                            <Button
                                key={example}
                                type="button"
                                variant="outline"
                                size="sm"
                                disabled={loading}
                                onClick={() => void send(example)}
                            >
                                {example}
                            </Button>
                        ))}
                    </div>
                </div>
                {history.map((turn, index) => (
                    <div
                        key={index}
                        data-role={turn.role}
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
                    <div data-role="user" className="max-w-[85%] self-end rounded-lg bg-slate-900 px-3 py-2 text-slate-50">
                        <p className="whitespace-pre-wrap text-sm">{pending}</p>
                    </div>
                )}
                {loading && (
                    <div data-role="assistant" className="max-w-[85%] self-start rounded-lg bg-slate-100 px-3 py-2 text-slate-900">
                        <p role="status" className="text-sm text-slate-500">Pensando...</p>
                    </div>
                )}
            </div>
            {error !== null && (
                <div role="alert" className="text-sm text-red-700">
                    {error}
                </div>
            )}

            <form
                className="flex items-end gap-2"
                onSubmit={(event) => {
                    event.preventDefault();
                    void send();
                }}
            >
                <Textarea
                    aria-label="Pregunta"
                    maxLength={ASSISTANT_MAX_QUESTION}
                    rows={1}
                    placeholder="Escribe tu pregunta..."
                    className="min-h-10 resize-none"
                    value={draft}
                    onChange={(event) => setDraft(event.target.value)}
                    onKeyDown={handleKeyDown}
                />
                <Button
                    type="submit"
                    size="icon"
                    aria-label="Enviar"
                    disabled={loading || draft.trim() === ""}
                >
                    <Send className="h-4 w-4" />
                </Button>
            </form>
        </section>
    );
}
