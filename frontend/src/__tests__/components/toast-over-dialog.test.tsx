import { describe, it, expect, vi, beforeEach } from "vitest";
import { useEffect } from "react";
import { render, screen, fireEvent, act, waitFor } from "@testing-library/react";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Sheet, SheetContent, SheetTitle, SheetDescription } from "@/components/ui/sheet";
import { Toaster } from "@/components/ui/toaster";
import { toast } from "@/hooks/use-toast";

const layout = vi.hoisted(() => ({ mobile: false }));

vi.mock("@/hooks/use-mobile-layout", () => ({
  useMobileLayout: () => layout.mobile,
}));

beforeEach(() => {
  layout.mobile = false;
});

// Issue #555: el aviso debe verse y poder cerrarse con un dialogo o una hoja abierta
function zIndexOf(element: Element | null): number {
  const match = element?.className.match(/z-\[(\d+)\]/) ?? element?.className.match(/z-(\d+)/);
  return match ? Number(match[1]) : 0;
}

function showErrorToast() {
  act(() => {
    toast({ variant: "destructive", title: "Error de prueba", description: "Campo vacio" });
  });
}

// Radix DismissableLayer registra su listener de pointerdown con setTimeout(0)
function waitForDismissableLayer() {
  return act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));
}

describe("Toast sobre dialogos y hojas", () => {
  it("el contenedor de toasts tiene z-index superior al del dialogo y su overlay", () => {
    render(
      <>
        <Dialog open>
          <DialogContent>
            <DialogTitle>Formulario</DialogTitle>
            <DialogDescription>Descripcion</DialogDescription>
          </DialogContent>
        </Dialog>
        <Toaster />
      </>
    );
    showErrorToast();

    const viewport = screen.getByRole("region", { name: /notifications/i, hidden: true }).querySelector("ol");
    const dialog = screen.getByRole("dialog");
    const overlay = document.querySelector("[data-state=open].bg-black\\/80");

    expect(viewport).not.toBeNull();
    expect(zIndexOf(viewport)).toBeGreaterThan(zIndexOf(dialog));
    expect(zIndexOf(viewport)).toBeGreaterThan(zIndexOf(overlay));
  });

  it("el contenedor de toasts tiene z-index superior al de la hoja", () => {
    render(
      <>
        <Sheet open>
          <SheetContent>
            <SheetTitle>Hoja</SheetTitle>
            <SheetDescription>Descripcion</SheetDescription>
          </SheetContent>
        </Sheet>
        <Toaster />
      </>
    );
    showErrorToast();

    const viewport = screen.getByRole("region", { name: /notifications/i, hidden: true }).querySelector("ol");
    expect(zIndexOf(viewport)).toBeGreaterThan(zIndexOf(screen.getByRole("dialog")));
  });

  it("el toast es pulsable con el dialogo abierto y pulsarlo no cierra el dialogo", async () => {
    const onOpenChange = vi.fn();
    render(
      <>
        <Dialog open onOpenChange={onOpenChange}>
          <DialogContent>
            <DialogTitle>Formulario</DialogTitle>
            <DialogDescription>Descripcion</DialogDescription>
          </DialogContent>
        </Dialog>
        <Toaster />
      </>
    );
    showErrorToast();

    const toastEl = screen.getByText("Error de prueba").closest("li") as HTMLElement;
    expect(toastEl.className).toContain("pointer-events-auto");

    await waitForDismissableLayer();
    fireEvent.pointerDown(toastEl);
    expect(onOpenChange).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    // Control: fuera del aviso el dialogo si se cierra
    fireEvent.pointerDown(document.body);
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});

// Issue #744: en movil el aviso va arriba para no tapar los botones de la hoja
// z-index de SelectContent (select.tsx) y PopoverContent (popover.tsx)
const SELECT_Z_INDEX = 110;
const POPOVER_Z_INDEX = 150;

type OverlayProps = { onOpenChange: (open: boolean) => void };

const overlays = [
  {
    name: "dialogo",
    Overlay: ({ onOpenChange }: OverlayProps) => (
      <Dialog open onOpenChange={onOpenChange}>
        <DialogContent>
          <DialogTitle>Formulario</DialogTitle>
          <DialogDescription>Descripcion</DialogDescription>
        </DialogContent>
      </Dialog>
    ),
  },
  {
    name: "hoja",
    Overlay: ({ onOpenChange }: OverlayProps) => (
      <Sheet open onOpenChange={onOpenChange}>
        <SheetContent side="bottom">
          <SheetTitle>Hoja</SheetTitle>
          <SheetDescription>Descripcion</SheetDescription>
        </SheetContent>
      </Sheet>
    ),
  },
];

describe.each(overlays)("Toast en movil con $name abierto", ({ Overlay }) => {
  function renderMobile() {
    layout.mobile = true;
    const onOpenChange = vi.fn();
    render(
      <>
        <Overlay onOpenChange={onOpenChange} />
        <Toaster />
      </>
    );
    showErrorToast();
    const viewport = document.querySelector("[data-toast-viewport]") as HTMLElement;
    return { onOpenChange, viewport };
  }

  it("el contenedor va arriba, respetando el area segura", () => {
    const { viewport } = renderMobile();
    const classes = viewport.className.split(/\s+/);

    expect(classes).toContain("top-[calc(env(safe-area-inset-top)+0.5rem)]");
    expect(classes).toContain("bottom-auto");
    expect(viewport.className).not.toContain("bottom-[calc(4.25rem");
    // En telefono horizontal aplican las variantes sm: y no deben devolverlo abajo
    expect(classes).not.toContain("sm:top-auto");
    expect(classes).not.toContain("sm:bottom-0");
  });

  it("el contenedor queda por encima de la capa abierta, los selectores y los popover", () => {
    const { viewport } = renderMobile();
    const content = screen.getByRole("dialog");
    const overlay = document.querySelector("[data-state=open].bg-black\\/80");

    expect(overlay).not.toBeNull();
    expect(zIndexOf(viewport)).toBeGreaterThan(zIndexOf(content));
    expect(zIndexOf(viewport)).toBeGreaterThan(zIndexOf(overlay));
    expect(zIndexOf(viewport)).toBeGreaterThan(SELECT_Z_INDEX);
    expect(zIndexOf(viewport)).toBeGreaterThan(POPOVER_Z_INDEX);
  });

  it("el aviso es pulsable y pulsarlo no cierra la capa", async () => {
    const { onOpenChange } = renderMobile();
    const toastEl = screen.getByText("Error de prueba").closest("li") as HTMLElement;

    expect(toastEl.className.split(/\s+/)).toContain("pointer-events-auto");
    await waitForDismissableLayer();
    fireEvent.pointerDown(toastEl);
    expect(onOpenChange).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    // Control: fuera del aviso la capa si se cierra
    fireEvent.pointerDown(document.body);
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});

describe("Anuncio y avisos tempranos", () => {
  it("con un dialogo modal abierto el aviso se anuncia a lectores de pantalla", async () => {
    layout.mobile = true;
    render(
      <>
        <Dialog open>
          <DialogContent>
            <DialogTitle>Formulario</DialogTitle>
            <DialogDescription>Descripcion</DialogDescription>
          </DialogContent>
        </Dialog>
        <Toaster />
      </>
    );
    act(() => {
      toast({ title: "Aviso anunciado" });
    });

    // Radix Toast monta el anuncio en document.body tras un par de frames
    const announcement = await waitFor(() => {
      const found = Array.from(document.body.querySelectorAll('[role="status"][aria-live]')).find(
        (element) => element.textContent?.includes("Aviso anunciado")
      );
      expect(found).toBeDefined();
      return found as Element;
    });
    expect(announcement.closest('[aria-hidden="true"]')).toBeNull();
  });

  // Issue #744: p. ej. el guard de /manager avisa desde un efecto antes de que Toaster se suscriba
  it("muestra el aviso lanzado desde el efecto de un componente montado antes que Toaster", () => {
    function EarlyNotice() {
      useEffect(() => {
        toast({ title: "Aviso temprano" });
      }, []);
      return null;
    }

    render(
      <>
        <EarlyNotice />
        <Toaster />
      </>
    );

    expect(screen.getByText("Aviso temprano", { selector: "li *" })).toBeInTheDocument();
  });
});
