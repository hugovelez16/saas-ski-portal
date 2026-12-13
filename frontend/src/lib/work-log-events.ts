const listeners = new Set<() => void>();

/**
 * Notifica a las vistas con estado local (como /list) que se ha creado o actualizado un turno.
 */
export function notifyWorkLogsChanged(): void {
    listeners.forEach((listener) => listener());
}

/**
 * Suscribe una vista a cambios de turnos realizados fuera de ella. Devuelve la funcion de limpieza.
 */
export function subscribeWorkLogsChanged(listener: () => void): () => void {
    listeners.add(listener);
    return () => {
        listeners.delete(listener);
    };
}
