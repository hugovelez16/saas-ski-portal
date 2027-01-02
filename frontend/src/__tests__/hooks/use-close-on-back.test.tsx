import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import React, { useState } from "react";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { UnsavedChangesGuard } from "@/components/unsaved-changes-guard";
import { resetCloseOnBackState, useCloseOnBack } from "@/hooks/use-close-on-back";
import { useUnsavedChanges } from "@/hooks/use-unsaved-changes";

// Issue #743: el boton atras del sistema cierra hojas y dialogos antes de salir de la pantalla.

const routerMock = vi.hoisted(() => ({
  push: vi.fn(),
  replace: vi.fn(),
  back: vi.fn(),
  refresh: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => routerMock,
}));

class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", ResizeObserverStub);

const TITULO = "Cambios sin guardar";
const SALIR = "Salir sin guardar";
const SEGUIR = "Seguir editando";

// Deja correr el tick diferido del hook y los recorridos asincronos del historial de jsdom.
async function asentar() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 50));
  });
}

function atras() {
  act(() => {
    window.history.back();
  });
}

async function esperarNivel(nivel: number) {
  await waitFor(() => expect(window.history.state?.__overlay).toBe(nivel));
  await asentar();
}

// El historial esta como antes de abrir nada: entrada actual intacta y un atras llega a la previa.
async function comprobarHistorialIntacto() {
  await waitFor(() => expect(window.history.state).toEqual({ marca: "pagina" }));
  await asentar();
  expect(window.location.pathname).toBe("/pagina");
  expect(window.history.state).toEqual({ marca: "pagina" });
  atras();
  await waitFor(() => expect(window.history.state).toEqual({ marca: "previa" }));
  expect(window.location.pathname).toBe("/previa");
}

interface OverlayProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function DialogoPrueba({ open, onOpenChange }: OverlayProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent aria-describedby={undefined}>
        <DialogTitle>Dialogo de prueba</DialogTitle>
      </DialogContent>
    </Dialog>
  );
}

function HojaPrueba({ open, onOpenChange }: OverlayProps) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent aria-describedby={undefined}>
        <SheetTitle>Hoja de prueba</SheetTitle>
      </SheetContent>
    </Sheet>
  );
}

const OVERLAYS = [
  ["Dialog", DialogoPrueba, "Dialogo de prueba"],
  ["Sheet", HojaPrueba, "Hoja de prueba"],
] as const;

// Overlay controlado con boton para abrirlo; `espia` registra los cambios pedidos.
function Controlado({
  Overlay,
  espia,
}: {
  Overlay: (props: OverlayProps) => React.ReactElement;
  espia: (open: boolean) => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button onClick={() => setOpen(true)}>Abrir</button>
      <Overlay
        open={open}
        onOpenChange={(next) => {
          espia(next);
          setOpen(next);
        }}
      />
    </>
  );
}

function Pagina({ dirty, espia }: { dirty: boolean; espia?: (open: boolean) => void }) {
  useUnsavedChanges(dirty);
  return (
    <>
      <UnsavedChangesGuard />
      <Controlado Overlay={DialogoPrueba} espia={espia ?? (() => {})} />
    </>
  );
}

function abrir() {
  fireEvent.click(screen.getByRole("button", { name: "Abrir" }));
}

beforeEach(() => {
  resetCloseOnBackState();
  routerMock.push.mockReset();
  routerMock.replace.mockReset();
  window.history.pushState({ marca: "previa" }, "", "/previa");
  window.history.pushState({ marca: "pagina" }, "", "/pagina");
});

afterEach(async () => {
  cleanup();
  // Los history.go pendientes del desmontaje no deben colarse en el test siguiente.
  await asentar();
  vi.restoreAllMocks();
});

describe.each(OVERLAYS)("useCloseOnBack en %sContent", (_nombre, Overlay, titulo) => {
  it("al abrir apila una entrada con la misma URL y conserva el state anterior", async () => {
    // Issue #743: entrada propia con __overlay sobre el state anterior
    const href = window.location.href;
    render(<Controlado Overlay={Overlay} espia={vi.fn()} />);

    abrir();

    await esperarNivel(1);
    expect(window.history.state).toEqual({ marca: "pagina", __overlay: 1 });
    expect(window.location.href).toBe(href);
  });

  it("atras llama a onOpenChange(false) sin cambiar de ruta", async () => {
    // Issue #743: el popstate cierra el overlay
    const espia = vi.fn();
    render(<Controlado Overlay={Overlay} espia={espia} />);
    abrir();
    await esperarNivel(1);

    atras();

    await waitFor(() => expect(screen.queryByText(titulo)).toBeNull());
    expect(espia.mock.calls).toEqual([[false]]);
    await comprobarHistorialIntacto();
  });

  it.each(["boton Cerrar", "Escape", "fuera", "atras"])(
    "abrir y cerrar varias veces por %s no apila entradas",
    async (via) => {
      // Issue #743: al cerrar por cualquier via se retira la entrada propia
      const espia = vi.fn();
      render(<Controlado Overlay={Overlay} espia={espia} />);

      for (let vuelta = 0; vuelta < 3; vuelta += 1) {
        abrir();
        await esperarNivel(1);
        if (via === "boton Cerrar") fireEvent.click(screen.getByRole("button", { name: "Cerrar" }));
        else if (via === "Escape") fireEvent.keyDown(document, { key: "Escape" });
        else if (via === "fuera") fireEvent.pointerDown(document.body);
        else atras();
        await waitFor(() => expect(screen.queryByText(titulo)).toBeNull());
        await waitFor(() => expect(window.history.state).toEqual({ marca: "pagina" }));
        await asentar();
      }

      expect(espia.mock.calls).toEqual([[false], [false], [false]]);
      await comprobarHistorialIntacto();
    },
  );

  it("si onOpenChange se ignora, la entrada se vuelve a apilar", async () => {
    // Issue #743: un overlay que rechaza el cierre conserva su entrada
    const espia = vi.fn();
    render(<Overlay open onOpenChange={espia} />);
    await esperarNivel(1);

    atras();
    await waitFor(() => expect(espia).toHaveBeenCalledTimes(1));
    await esperarNivel(1);

    atras();
    await waitFor(() => expect(espia).toHaveBeenCalledTimes(2));
    await esperarNivel(1);

    expect(espia.mock.calls).toEqual([[false], [false]]);
    expect(screen.getByText(titulo)).toBeInTheDocument();
    expect(window.location.pathname).toBe("/pagina");
  });
});

describe("useCloseOnBack: casos generales", () => {
  it("un Dialog no controlado tambien se cierra con atras", async () => {
    // Issue #743: DialogContent usa el hook, controlado o no
    render(
      <Dialog>
        <DialogTrigger>Abrir</DialogTrigger>
        <DialogContent aria-describedby={undefined}>
          <DialogTitle>Dialogo no controlado</DialogTitle>
        </DialogContent>
      </Dialog>,
    );
    abrir();
    await esperarNivel(1);

    atras();

    await waitFor(() => expect(screen.queryByText("Dialogo no controlado")).toBeNull());
    await comprobarHistorialIntacto();
  });

  it("el hook usado directamente apila con open=true y retira al pasar a false", async () => {
    // Issue #743: contrato del hook
    const onOpenChange = vi.fn();
    function Sonda({ open }: { open: boolean }) {
      useCloseOnBack(open, onOpenChange);
      return null;
    }
    const { rerender } = render(<Sonda open={false} />);
    await asentar();
    expect(window.history.state).toEqual({ marca: "pagina" });

    rerender(<Sonda open />);
    await esperarNivel(1);

    rerender(<Sonda open={false} />);
    await comprobarHistorialIntacto();
    expect(onOpenChange).not.toHaveBeenCalled();
  });

  it("cerrar uno y abrir otro en el mismo tick no cambia el historial", async () => {
    // Issue #743: relevo de overlays sin pushState ni go
    function Relevo({ cual }: { cual: "dialogo" | "hoja" }) {
      return (
        <>
          <DialogoPrueba open={cual === "dialogo"} onOpenChange={() => {}} />
          <HojaPrueba open={cual === "hoja"} onOpenChange={() => {}} />
        </>
      );
    }
    const { rerender } = render(<Relevo cual="dialogo" />);
    await esperarNivel(1);
    const push = vi.spyOn(window.history, "pushState");
    const go = vi.spyOn(window.history, "go");
    const back = vi.spyOn(window.history, "back");

    rerender(<Relevo cual="hoja" />);
    await asentar();

    expect(push).not.toHaveBeenCalled();
    expect(go).not.toHaveBeenCalled();
    expect(back).not.toHaveBeenCalled();
    expect(window.history.state).toEqual({ marca: "pagina", __overlay: 1 });
  });

  it("con dos overlays atras cierra solo el superior, de uno en uno", async () => {
    // Issue #743: pila de overlays con niveles 1..n
    const cerrarDialogo = vi.fn();
    const cerrarHoja = vi.fn();
    function Dos() {
      const [dialogo, setDialogo] = useState(true);
      const [hoja, setHoja] = useState(false);
      return (
        <>
          <Dialog
            open={dialogo}
            onOpenChange={(open) => {
              cerrarDialogo(open);
              setDialogo(open);
            }}
          >
            <DialogContent aria-describedby={undefined}>
              <DialogTitle>Dialogo de prueba</DialogTitle>
              <button onClick={() => setHoja(true)}>Abrir hoja</button>
            </DialogContent>
          </Dialog>
          <HojaPrueba
            open={hoja}
            onOpenChange={(open) => {
              cerrarHoja(open);
              setHoja(open);
            }}
          />
        </>
      );
    }
    render(<Dos />);
    await esperarNivel(1);
    fireEvent.click(screen.getByRole("button", { name: "Abrir hoja" }));
    await esperarNivel(2);

    atras();
    await waitFor(() => expect(screen.queryByText("Hoja de prueba")).toBeNull());
    await esperarNivel(1);
    expect(cerrarHoja.mock.calls).toEqual([[false]]);
    expect(cerrarDialogo).not.toHaveBeenCalled();
    expect(screen.getByText("Dialogo de prueba")).toBeInTheDocument();

    atras();
    await waitFor(() => expect(screen.queryByText("Dialogo de prueba")).toBeNull());
    expect(cerrarDialogo.mock.calls).toEqual([[false]]);
    await comprobarHistorialIntacto();
  });

  it("un listener popstate de window no recibe el popstate que cierra un overlay", async () => {
    // Issue #743: el popstate del overlay no llega al resto de la aplicacion
    const ajeno = vi.fn();
    window.addEventListener("popstate", ajeno);
    try {
      render(<Controlado Overlay={DialogoPrueba} espia={vi.fn()} />);
      abrir();
      await esperarNivel(1);

      atras();
      await waitFor(() => expect(screen.queryByText("Dialogo de prueba")).toBeNull());
      await asentar();
      expect(ajeno).not.toHaveBeenCalled();

      // Sin overlays, el atras vuelve a llegar al resto.
      atras();
      await waitFor(() => expect(ajeno).toHaveBeenCalledTimes(1));
    } finally {
      window.removeEventListener("popstate", ajeno);
    }
  });
});

describe("useCloseOnBack con UnsavedChangesGuard", () => {
  it("con cambios, atras sigue pidiendo confirmacion y no deja entradas huerfanas", async () => {
    // Issue #743 y #547: el dialogo de confirmacion no participa en la pila
    const { rerender } = render(<Pagina dirty />);
    await asentar();

    atras();
    expect(await screen.findByText(TITULO)).toBeInTheDocument();
    await asentar();
    expect(window.history.state?.__overlay).toBeUndefined();

    fireEvent.click(screen.getByRole("button", { name: SEGUIR }));
    await waitFor(() => expect(screen.queryByText(TITULO)).toBeNull());
    await asentar();

    rerender(<Pagina dirty={false} />);
    await comprobarHistorialIntacto();
  });

  it("con cambios, abrir y cerrar un dialogo por boton no pide confirmacion ni apila entradas", async () => {
    // Issue #743: retirar la entrada propia no es un atras del usuario
    const { rerender } = render(<Pagina dirty />);
    await asentar();

    for (let vuelta = 0; vuelta < 2; vuelta += 1) {
      abrir();
      await esperarNivel(1);
      fireEvent.click(screen.getByRole("button", { name: "Cerrar" }));
      await waitFor(() => expect(window.history.state?.__overlay).toBeUndefined());
      await asentar();
      expect(screen.queryByText(TITULO)).toBeNull();
    }

    rerender(<Pagina dirty={false} />);
    await comprobarHistorialIntacto();
  });

  it("el primer atras cierra el dialogo, el segundo pide confirmacion y salir abandona la pagina", async () => {
    // Issue #743: dialogo abierto sobre pagina con cambios
    const espia = vi.fn();
    render(<Pagina dirty espia={espia} />);
    await asentar();
    abrir();
    await esperarNivel(1);

    atras();
    await waitFor(() => expect(screen.queryByText("Dialogo de prueba")).toBeNull());
    await asentar();
    expect(espia.mock.calls).toEqual([[false]]);
    expect(screen.queryByText(TITULO)).toBeNull();
    expect(window.location.pathname).toBe("/pagina");

    atras();
    expect(await screen.findByText(TITULO)).toBeInTheDocument();
    await asentar();

    fireEvent.click(screen.getByRole("button", { name: SALIR }));
    await waitFor(() => expect(window.history.state).toEqual({ marca: "previa" }));
    expect(window.location.pathname).toBe("/previa");
  });

  it.each([1, 2])("ensuciar dentro del dialogo y cerrarlo %s veces no deja entradas", async (veces) => {
    // Issue #743: el formulario vive dentro del dialogo y se limpia al cerrarlo
    function Formulario() {
      const [open, setOpen] = useState(false);
      const [dirty, setDirty] = useState(false);
      useUnsavedChanges(dirty);
      return (
        <>
          <UnsavedChangesGuard />
          <button onClick={() => setOpen(true)}>Abrir</button>
          <DialogoPrueba
            open={open}
            onOpenChange={(next) => {
              setOpen(next);
              setDirty(false);
            }}
          />
          <button onClick={() => setDirty(true)}>Ensuciar</button>
        </>
      );
    }
    render(<Formulario />);

    for (let vuelta = 0; vuelta < veces; vuelta += 1) {
      abrir();
      await esperarNivel(1);
      fireEvent.click(screen.getByText("Ensuciar"));
      await asentar();
      fireEvent.click(screen.getByRole("button", { name: "Cerrar" }));
      await waitFor(() => expect(window.history.state).toEqual({ marca: "pagina" }));
      await asentar();
    }

    expect(screen.queryByText(TITULO)).toBeNull();
    await comprobarHistorialIntacto();
  });

  it("con overlays bajo la centinela, 'Salir sin guardar' sale de la pagina", async () => {
    // Issue #743: el formulario se ensucia con el dialogo ya abierto
    const { rerender } = render(<Pagina dirty={false} />);
    abrir();
    await esperarNivel(1);
    rerender(<Pagina dirty />);
    await asentar();

    atras();
    expect(await screen.findByText(TITULO)).toBeInTheDocument();
    await asentar();

    fireEvent.click(screen.getByRole("button", { name: SALIR }));
    await waitFor(() => expect(window.history.state).toEqual({ marca: "previa" }));
    await asentar();
    expect(window.location.pathname).toBe("/previa");
  });
});
