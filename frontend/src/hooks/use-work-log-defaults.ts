"use client";

import { useEffect, useMemo, useRef, type Dispatch, type SetStateAction } from "react";
import { useQuery } from "@tanstack/react-query";
import type { WorkLogCreate } from "@/lib/types";
import { getWorkLogs } from "@/lib/api/v2/work-log-queries";
import { getActiveWorklogDefinitions } from "@/lib/worklog-definitions";

// Issue #561: valores por defecto del alta de turno a partir de los ultimos turnos del usuario.
// - Tipo: una vez por apertura, el del turno mas reciente si sigue activo.
// - Horas: las del ultimo turno del tipo actual (no aplica a unidades days ni fixed).
//   Solo se rellena un campo vacio o que aun tenga la sugerencia anterior; lo escrito a mano no se pisa.

const DEFAULTS_LIMIT = 50;

type Suggestion = { start: string | null; end: string | null };

export interface UseWorkLogDefaultsParams {
    /** Diálogo abierto. */
    open: boolean;
    /** Solo en alta (sin turno a editar). */
    enabled: boolean;
    companyId?: string | null;
    /** Usuario al que se sugiere; null si no hay exactamente uno (manager con varios usuarios). */
    userId?: string | null;
    /** Definiciones de tipos de la empresa (se filtran a activas). */
    definitions?: Record<string, any> | null;
    logType: string;
    setLogType: (type: string) => void;
    setFormData: Dispatch<SetStateAction<Partial<WorkLogCreate>>>;
    /** Tipo ya fijado por el llamador (initialData.type): no se preselecciona. */
    initialType?: string | null;
    /** Lo marca el llamador al elegir tipo a mano (WorkLogForm onTypePicked). Se reinicia por apertura. */
    typePickedRef: { current: boolean };
}

const toHHMM = (value?: string | null): string | null => (value ? value.slice(0, 5) : null);

/**
 * Aplica la sugerencia nueva sobre un campo de hora. `before` es la sugerencia anterior que el
 * propio hook puso; `after` la nueva. Un campo vacio o igual a `before` se reemplaza; lo demas no.
 */
function pickTime(current: string | null, before: string | null, after: string | null): string | null {
    if (after === null) {
        return before !== null && current === before ? null : current;
    }
    return !current || current === before ? after : current;
}

export function useWorkLogDefaults({
    open,
    enabled,
    companyId,
    userId,
    definitions,
    logType,
    setLogType,
    setFormData,
    initialType,
    typePickedRef,
}: UseWorkLogDefaultsParams) {
    const activeDefinitions = useMemo(() => getActiveWorklogDefinitions(definitions), [definitions]);
    const active = open && enabled && Boolean(companyId) && Boolean(userId);

    const { data } = useQuery({
        queryKey: ["workLogs", "defaults", companyId, userId],
        queryFn: () =>
            getWorkLogs({ companyId: companyId as string, userId: userId as string, limit: DEFAULTS_LIMIT }),
        enabled: active,
    });

    const suggestionRef = useRef<Suggestion>({ start: null, end: null });

    const unit = logType ? activeDefinitions[logType]?.unit : undefined;

    // Reinicio por apertura. Va primero para que los efectos siguientes vean el estado limpio.
    useEffect(() => {
        if (!open) return;
        typePickedRef.current = Boolean(initialType);
        suggestionRef.current = { start: null, end: null };
    }, [open, initialType, typePickedRef]);

    // Tipo: una sola vez por apertura, cuando llegan los datos y el usuario no ha elegido tipo.
    useEffect(() => {
        if (!active || !data || typePickedRef.current) return;
        // Las definiciones pueden llegar despues que los turnos: no consumir la preseleccion sin ellas.
        if (Object.keys(activeDefinitions).length === 0) return;
        typePickedRef.current = true;
        const latest = data[0];
        if (latest?.type && activeDefinitions[latest.type] && latest.type !== logType) {
            setLogType(latest.type);
        }
    }, [active, data, activeDefinitions, logType, setLogType, typePickedRef]);

    // Horas: sugerencia del ultimo turno del tipo actual.
    useEffect(() => {
        // Sin datos (carga, error o usuario cambiado) no hay sugerencia: se limpia la propia anterior.
        const turn = active && data && unit !== "days" && unit !== "fixed"
            ? data.find((t) => t.type === logType)
            : undefined;
        const next: Suggestion = {
            start: turn ? toHHMM(turn.startTime) : null,
            end: turn ? toHHMM(turn.endTime) : null,
        };
        // Se captura la sugerencia anterior fuera del updater para que sea idempotente (StrictMode).
        const before = suggestionRef.current;
        suggestionRef.current = next;

        setFormData((prev) => {
            const startTime = pickTime(prev.startTime ?? null, before.start, next.start);
            // Si el inicio no es el sugerido (lo fija el usuario o la hora inicial del alta) y la fin sugerida
            // no es posterior a el, la sugerencia de fin no encaja: no se aplica (HH:MM compara bien como texto).
            const endConflicts =
                next.end !== null && startTime !== null && next.end <= startTime && startTime !== next.start;
            const endTime = pickTime(prev.endTime ?? null, before.end, endConflicts ? null : next.end);
            if (startTime === (prev.startTime ?? null) && endTime === (prev.endTime ?? null)) return prev;
            return { ...prev, startTime, endTime };
        });
    }, [active, data, logType, unit, setFormData]);

}
