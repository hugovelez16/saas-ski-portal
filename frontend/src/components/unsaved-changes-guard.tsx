"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { overlayHistoryLevel, removeSentinelEntry } from "@/hooks/use-close-on-back";
import {
  allowUnload,
  cancelPendingNavigation,
  confirmNavigation,
  hasUnsavedChanges,
  proceedPendingNavigation,
  useUnsavedChangesState,
} from "@/hooks/use-unsaved-changes";

// El App Router no ofrece ningun evento para interceptar la navegacion interna (issue #547), por eso
// se interceptan los clics en enlaces (en captura, antes que next/link) y el boton atras mediante una
// entrada centinela en el historial, con la misma URL que la pagina con cambios.

let sentinelHref: string | null = null;
// Hay un history.back() propio en vuelo: su popstate no es del usuario.
let removingSentinel = false;
// El usuario ha confirmado salir con el boton atras: el popstate de history.go(-2) se ignora.
let leaving = false;

function pushSentinel(href: string): void {
  window.history.pushState(window.history.state, "", href);
  sentinelHref = href;
}

function resetHistoryState(): void {
  sentinelHref = null;
  removingSentinel = false;
  leaving = false;
  allowUnload(false);
}

/**
 * Navegacion programatica protegida: pide confirmacion si hay cambios sin guardar. Con la centinela
 * activa sustituye la entrada en lugar de apilar, para no duplicar la pagina en el historial.
 */
export function guardedNavigate(router: { push: (href: string) => void; replace: (href: string) => void }, href: string): void {
  confirmNavigation(() => {
    if (sentinelHref !== null) router.replace(href);
    else router.push(href);
  });
}

export function UnsavedChangesGuard() {
  const router = useRouter();
  const { dirty, pending } = useUnsavedChangesState();

  useEffect(() => {
    const handleClick = (event: MouseEvent) => {
      if (!hasUnsavedChanges() || event.defaultPrevented || event.button !== 0) return;
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      const anchor = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>("a[href]") : null;
      if (!anchor || anchor.hasAttribute("download")) return;
      if (anchor.target && anchor.target !== "_self") return;
      const url = new URL(anchor.href, window.location.href);
      if (url.origin !== window.location.origin) return;
      if (url.pathname + url.search === window.location.pathname + window.location.search) return;
      // Sin stopPropagation: next/link respeta defaultPrevented y las hojas moviles se cierran igual.
      event.preventDefault();
      const href = url.pathname + url.search + url.hash;
      guardedNavigate(router, href);
    };

    const handlePopState = () => {
      if (removingSentinel) {
        removingSentinel = false;
        // Se volvio a editar antes de que llegara el popstate: hace falta otra centinela.
        if (hasUnsavedChanges()) pushSentinel(window.location.href);
        return;
      }
      if (leaving) {
        leaving = false;
        allowUnload(false);
        return;
      }
      if (!hasUnsavedChanges()) return;
      const current = window.location.href;
      // Otra URL: salto de varias entradas, ya se ha salido de la pagina. Solo ancla distinta: se sigue
      // en ella. En ninguno de los dos casos se apila centinela.
      if (sentinelHref !== null && current !== sentinelHref) return;
      pushSentinel(current);
      confirmNavigation(() => {
        // Un overlay abierto bajo la centinela anade su propia entrada (#743).
        const steps = 2 + overlayHistoryLevel();
        // Sin entradas anteriores no hay a donde volver y go() no haria nada.
        if (window.history.length <= steps) {
          leaving = false;
          router.replace("/home");
          return;
        }
        leaving = true;
        allowUnload(true);
        // Descarta la centinela, las entradas de overlay y la de la pagina actual.
        window.history.go(-steps);
      });
    };

    window.addEventListener("click", handleClick, true);
    window.addEventListener("popstate", handlePopState);
    return () => {
      window.removeEventListener("click", handleClick, true);
      window.removeEventListener("popstate", handlePopState);
    };
  }, [router]);

  useEffect(() => {
    // Con un back() propio en vuelo, el manejador de popstate decide cuando llegue.
    if (removingSentinel) return;
    if (dirty) {
      if (sentinelHref !== window.location.href) pushSentinel(window.location.href);
      return;
    }
    if (sentinelHref === null) return;
    // Si la URL ya cambio hubo una navegacion: un back() la desharia.
    const stillOnSentinel = sentinelHref === window.location.href;
    sentinelHref = null;
    leaving = false;
    allowUnload(false);
    // Con overlays de por medio retira la entrada el propio modulo de overlays (#743).
    if (stillOnSentinel && !removeSentinelEntry()) {
      removingSentinel = true;
      window.history.back();
    }
  }, [dirty]);

  useEffect(() => resetHistoryState, []);

  return (
    <Dialog open={pending} onOpenChange={(open) => !open && cancelPendingNavigation()}>
      {/* El atras lo gestiona la centinela: con el aviso abierto se vuelve a mostrar. */}
      <DialogContent variant="alert" closeOnBack={false}>
        <DialogHeader>
          <DialogTitle>Cambios sin guardar</DialogTitle>
          <DialogDescription>Si sales ahora, se perderán los cambios que no hayas guardado.</DialogDescription>
        </DialogHeader>
        <DialogFooter className="gap-2 sm:gap-0">
          <Button type="button" variant="outline" onClick={proceedPendingNavigation}>
            Salir sin guardar
          </Button>
          <Button type="button" onClick={cancelPendingNavigation}>
            Seguir editando
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
