import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent, act } from "@testing-library/react";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Sheet, SheetContent, SheetTitle, SheetDescription } from "@/components/ui/sheet";
import { Toaster } from "@/components/ui/toaster";
import { toast } from "@/hooks/use-toast";

vi.mock("@/hooks/use-mobile-layout", () => ({
  useMobileLayout: () => false,
}));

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

  it("el toast es pulsable con el dialogo abierto y pulsarlo no cierra el dialogo", () => {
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

    fireEvent.pointerDown(toastEl);
    expect(onOpenChange).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
});
