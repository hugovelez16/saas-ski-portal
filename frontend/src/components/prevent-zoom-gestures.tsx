"use client";

import { useEffect } from "react";

// Issue #742: iOS ignora user-scalable=no para el gesto de pellizco, por lo que
// los eventos gesturestart y gesturechange se cancelan en document mientras el
// componente esta montado. Requiere listeners no pasivos para poder llamar a preventDefault.
export function PreventZoomGestures() {
  useEffect(() => {
    const handler = (event: Event) => {
      event.preventDefault();
    };
    const types = ["gesturestart", "gesturechange"] as const;

    for (const type of types) {
      document.addEventListener(type, handler, { passive: false });
    }

    return () => {
      for (const type of types) {
        document.removeEventListener(type, handler);
      }
    };
  }, []);

  return null;
}
