"use client";

import { useEffect, useId, useSyncExternalStore } from "react";

// Cambios sin guardar (issue #547). El store vive a nivel de modulo para que cualquier formulario
// registre su estado y UnsavedChangesGuard (montado una vez en el layout) muestre un solo aviso.

const dirtyIds = new Set<string>();
const listeners = new Set<() => void>();
let pendingAction: (() => void) | null = null;
let unloadAllowed = false;

function emit(): void {
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

// El aviso de cierre o recarga lo registra el propio store: protege aunque el guard no este montado.
function warnBeforeUnload(event: BeforeUnloadEvent): void {
  if (unloadAllowed) return;
  event.preventDefault();
  event.returnValue = "";
}

function register(id: string): () => void {
  if (dirtyIds.size === 0) {
    // Una autorizacion de salida anterior no vale para cambios nuevos.
    unloadAllowed = false;
    window.addEventListener("beforeunload", warnBeforeUnload);
  }
  dirtyIds.add(id);
  emit();
  return () => {
    dirtyIds.delete(id);
    if (dirtyIds.size === 0) {
      window.removeEventListener("beforeunload", warnBeforeUnload);
      pendingAction = null;
    }
    emit();
  };
}

export function hasUnsavedChanges(): boolean {
  return dirtyIds.size > 0;
}

/** Evita el aviso nativo cuando el usuario ya ha confirmado que quiere salir. */
export function allowUnload(allowed: boolean): void {
  unloadAllowed = allowed;
}

/** Ejecuta `proceed` si no hay cambios; si los hay, lo deja pendiente de confirmacion. */
export function confirmNavigation(proceed: () => void): void {
  if (!hasUnsavedChanges()) {
    proceed();
    return;
  }
  pendingAction = proceed;
  emit();
}

export function cancelPendingNavigation(): void {
  pendingAction = null;
  emit();
}

export function proceedPendingNavigation(): void {
  const action = pendingAction;
  cancelPendingNavigation();
  action?.();
}

export function useUnsavedChanges(dirty: boolean): void {
  const id = useId();
  useEffect(() => {
    if (!dirty) return;
    return register(id);
  }, [dirty, id]);
}

export function useUnsavedChangesState(): { dirty: boolean; pending: boolean } {
  const dirty = useSyncExternalStore(subscribe, hasUnsavedChanges, () => false);
  const pending = useSyncExternalStore(subscribe, () => pendingAction !== null, () => false);
  return { dirty, pending };
}
